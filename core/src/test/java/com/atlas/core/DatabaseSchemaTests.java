package com.atlas.core;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import liquibase.Scope;
import liquibase.changelog.ChangeLogParameters;
import liquibase.command.CommandScope;
import liquibase.command.core.RollbackCountCommandStep;
import liquibase.command.core.helpers.DatabaseChangelogCommandStep;
import liquibase.command.core.helpers.DbUrlConnectionArgumentsCommandStep;
import liquibase.database.Database;
import liquibase.database.DatabaseFactory;
import liquibase.database.jvm.JdbcConnection;
import liquibase.resource.ClassLoaderResourceAccessor;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Checks the Liquibase changelog on a real Postgres: it validates, every changeset rolls back
 * cleanly and applies again, and the application role gets data access but nothing more.
 */
@Testcontainers
class DatabaseSchemaTests {

    private static final String CHANGELOG = "db/changelog/db.changelog-master.yaml";
    private static final List<String> APP_TABLES = List.of("tenants", "users", "memberships", "invitations");

    @Container
    static final PostgreSQLContainer POSTGRES = TestcontainersConfiguration.newPostgres();

    @BeforeEach
    void migrate() throws Exception {
        liquibase("update", Map.of());
    }

    @Test
    void changelogIsValid() throws Exception {
        liquibase("validate", Map.of());
    }

    @Test
    void everyChangesetRollsBackAndAppliesAgain() throws Exception {
        int applied = countRows("databasechangelog");
        assertThat(tablesPresent()).containsAll(APP_TABLES);

        liquibase("rollbackCount", Map.of(RollbackCountCommandStep.COUNT_ARG.getName(), applied));
        assertThat(countRows("databasechangelog")).isZero();
        assertThat(tablesPresent()).doesNotContainAnyElementsOf(APP_TABLES);

        liquibase("update", Map.of());
        assertThat(countRows("databasechangelog")).isEqualTo(applied);
        assertThat(tablesPresent()).containsAll(APP_TABLES);
    }

    @Test
    void appRoleCannotBypassRowLevelSecurity() throws SQLException {
        try (var owner = ownerConnection();
                var rs = owner.createStatement()
                        .executeQuery("select rolsuper, rolbypassrls from pg_roles where rolname = '"
                                + TestcontainersConfiguration.APP_USER + "'")) {
            assertThat(rs.next()).isTrue();
            assertThat(rs.getBoolean("rolsuper")).isFalse();
            assertThat(rs.getBoolean("rolbypassrls")).isFalse();
        }
    }

    @Test
    void appRoleCanWriteDataButNotChangeTheSchema() throws SQLException {
        try (var app = appConnection();
                var statement = app.createStatement()) {
            assertThat(statement.executeUpdate("insert into tenants (name) values ('Acme')"))
                    .isEqualTo(1);

            assertThatThrownBy(() -> statement.execute("create table sneaky (id int)"))
                    .hasMessageContaining("permission denied");
            assertThatThrownBy(() -> statement.execute("alter table tenants add column x int"))
                    .hasMessageContaining("must be owner");
            assertThatThrownBy(() -> statement.executeQuery("select * from databasechangelog"))
                    .hasMessageContaining("permission denied");
        }
    }

    @Test
    void emailsMustBeStoredLowerCase() throws SQLException {
        try (var app = appConnection();
                var statement = app.createStatement()) {
            assertThatThrownBy(
                            () -> statement.executeUpdate(
                                    "insert into users (email, display_name, password_hash) values ('Jane@Example.com', 'Jane', 'x')"))
                    .hasMessageContaining("users_email_lower_case");
        }
    }

    @Test
    void membershipRolesAreRestricted() throws SQLException {
        try (var app = appConnection();
                var statement = app.createStatement()) {
            statement.executeUpdate(
                    "insert into users (email, display_name, password_hash) values ('role-check@example.com', 'R', 'x')");
            statement.executeUpdate("insert into tenants (name) values ('Roles')");
            assertThatThrownBy(() -> statement.executeUpdate("""
                            insert into memberships (tenant_id, user_id, role)
                            select t.id, u.id, 'OWNER' from tenants t, users u
                            where t.name = 'Roles' and u.email = 'role-check@example.com'
                            """)).hasMessageContaining("memberships_role_valid");
        }
    }

    private static void liquibase(String command, Map<String, Object> arguments) throws Exception {
        try (var connection = ownerConnection()) {
            Database database =
                    DatabaseFactory.getInstance().findCorrectDatabaseImplementation(new JdbcConnection(connection));
            var parameters = new ChangeLogParameters(database);
            parameters.set("app_role", TestcontainersConfiguration.APP_USER);
            Scope.child(Scope.Attr.resourceAccessor, new ClassLoaderResourceAccessor(), () -> {
                var scope = new CommandScope(command)
                        .addArgumentValue(DbUrlConnectionArgumentsCommandStep.DATABASE_ARG, database)
                        .addArgumentValue(DatabaseChangelogCommandStep.CHANGELOG_FILE_ARG, CHANGELOG)
                        .addArgumentValue(DatabaseChangelogCommandStep.CHANGELOG_PARAMETERS, parameters);
                arguments.forEach(scope::addArgumentValue);
                scope.execute();
            });
        }
    }

    private static int countRows(String table) throws SQLException {
        try (var owner = ownerConnection();
                var rs = owner.createStatement().executeQuery("select count(*) from " + table)) {
            rs.next();
            return rs.getInt(1);
        }
    }

    private static List<String> tablesPresent() throws SQLException {
        var tables = new ArrayList<String>();
        try (var owner = ownerConnection();
                var rs = owner.createStatement()
                        .executeQuery("select tablename from pg_tables where schemaname = 'public'")) {
            while (rs.next()) {
                tables.add(rs.getString(1));
            }
        }
        return tables;
    }

    private static Connection ownerConnection() throws SQLException {
        return DriverManager.getConnection(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
    }

    private static Connection appConnection() throws SQLException {
        return DriverManager.getConnection(
                POSTGRES.getJdbcUrl(), TestcontainersConfiguration.APP_USER, TestcontainersConfiguration.APP_PASSWORD);
    }
}
