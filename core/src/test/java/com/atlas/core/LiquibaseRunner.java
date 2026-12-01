package com.atlas.core;

import java.sql.DriverManager;
import java.util.Map;
import liquibase.Scope;
import liquibase.changelog.ChangeLogParameters;
import liquibase.command.CommandScope;
import liquibase.command.core.helpers.DatabaseChangelogCommandStep;
import liquibase.command.core.helpers.DbUrlConnectionArgumentsCommandStep;
import liquibase.database.DatabaseFactory;
import liquibase.database.jvm.JdbcConnection;
import liquibase.resource.ClassLoaderResourceAccessor;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Runs Liquibase commands against a test container as the owner, the way the app does on start. */
final class LiquibaseRunner {

    static final String CHANGELOG = "db/changelog/db.changelog-master.yaml";

    private LiquibaseRunner() {}

    static void update(PostgreSQLContainer postgres) throws Exception {
        run(postgres, "update", Map.of());
    }

    static void run(PostgreSQLContainer postgres, String command, Map<String, Object> arguments) throws Exception {
        try (var connection =
                DriverManager.getConnection(postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword())) {
            var database =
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
}
