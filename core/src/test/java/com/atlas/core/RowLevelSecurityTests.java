package com.atlas.core;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Row-level security, checked in SQL as the application role.
 *
 * <p>Fixture: Acme and Globex. Alice is an admin of Acme and a member of Globex, Bob is only in
 * Acme, Carol is only in Globex. Acme has a pending invite for Dave; Globex has one for Bob.
 */
@Testcontainers
class RowLevelSecurityTests {

    private static final UUID ACME = UUID.randomUUID();
    private static final UUID GLOBEX = UUID.randomUUID();
    private static final UUID ALICE = UUID.randomUUID();
    private static final UUID BOB = UUID.randomUUID();
    private static final UUID CAROL = UUID.randomUUID();
    private static final UUID ALICE_SESSION = UUID.randomUUID();
    private static final UUID BOB_SESSION = UUID.randomUUID();

    @Container
    static final PostgreSQLContainer POSTGRES = TestcontainersConfiguration.newPostgres();

    @BeforeAll
    static void migrateAndSeed() throws Exception {
        LiquibaseRunner.update(POSTGRES);
        try (var owner = ownerConnection();
                var statement = owner.createStatement()) {
            statement.executeUpdate(
                    "insert into tenants (id, name) values ('%s', 'Acme'), ('%s', 'Globex')".formatted(ACME, GLOBEX));
            statement.executeUpdate("""
                    insert into users (id, email, display_name, password_hash) values
                      ('%s', 'alice@example.com', 'Alice', 'hash'),
                      ('%s', 'bob@example.com', 'Bob', 'hash'),
                      ('%s', 'carol@example.com', 'Carol', 'hash')
                    """.formatted(ALICE, BOB, CAROL));
            statement.executeUpdate("""
                    insert into memberships (tenant_id, user_id, role) values
                      ('%s', '%s', 'ADMIN'), ('%s', '%s', 'MEMBER'),
                      ('%s', '%s', 'MEMBER'), ('%s', '%s', 'ADMIN')
                    """.formatted(ACME, ALICE, ACME, BOB, GLOBEX, ALICE, GLOBEX, CAROL));
            statement.executeUpdate("""
                    insert into invitations (tenant_id, email, role, token_hash, expires_at) values
                      ('%s', 'dave@example.com', 'MEMBER', 'hash-acme-dave', now() + interval '7 days'),
                      ('%s', 'bob@example.com', 'EDITOR', 'hash-globex-bob', now() + interval '7 days')
                    """.formatted(ACME, GLOBEX));
            statement.executeUpdate("""
                    insert into sign_in_sessions (id, user_id, tenant_id, created_at, expires_at) values
                      ('%s', '%s', '%s', now(), now() + interval '30 days'),
                      ('%s', '%s', '%s', now(), now() + interval '30 days')
                    """.formatted(ALICE_SESSION, ALICE, ACME, BOB_SESSION, BOB, ACME));
            statement.executeUpdate("""
                    insert into refresh_tokens (id, session_id, user_id, token_hash, created_at, expires_at) values
                      (gen_random_uuid(), '%s', '%s', 'hash-alice-refresh', now(), now() + interval '7 days'),
                      (gen_random_uuid(), '%s', '%s', 'hash-bob-refresh', now(), now() + interval '7 days')
                    """.formatted(ALICE_SESSION, ALICE, BOB_SESSION, BOB));
            statement.executeUpdate("""
                    insert into documents (id, tenant_id, filename, content_type, size_bytes, content_hash,
                                           storage_key, status, created_at, updated_at) values
                      (gen_random_uuid(), '%s', 'acme.pdf', 'application/pdf', 1, repeat('a', 64), 'k1', 'UPLOADED', now(), now()),
                      (gen_random_uuid(), '%s', 'globex.pdf', 'application/pdf', 1, repeat('a', 64), 'k2', 'UPLOADED', now(), now())
                    """.formatted(ACME, GLOBEX));
        }
    }

    @Test
    void withoutASessionNothingIsVisible() throws SQLException {
        for (var table : List.of(
                "tenants",
                "users",
                "memberships",
                "invitations",
                "documents",
                "ai_settings",
                "conversations",
                "messages")) {
            assertThat(query(null, null, "select count(*) from " + table))
                    .as(table)
                    .containsExactly("0");
        }
    }

    @Test
    void aTokenForAcmeShowsOnlyAcmesPeopleAndInvites() throws SQLException {
        assertThat(query(ACME, ALICE, "select email from users order by email"))
                .containsExactly("alice@example.com", "bob@example.com");
        assertThat(query(ACME, ALICE, "select email from invitations")).containsExactly("dave@example.com");
    }

    @Test
    void aUserSeesTheirOwnMembershipsInEveryTenantForSwitching() throws SQLException {
        assertThat(query(ACME, ALICE, "select t.name from tenants t order by t.name"))
                .containsExactly("Acme", "Globex");
        assertThat(query(ACME, ALICE, "select tenant_id || ':' || user_id from memberships"))
                .containsExactlyInAnyOrder(ACME + ":" + ALICE, ACME + ":" + BOB, GLOBEX + ":" + ALICE)
                .doesNotContain(GLOBEX + ":" + CAROL);
    }

    @Test
    void tenantsAUserDoesNotBelongToStayHidden() throws SQLException {
        assertThat(query(ACME, BOB, "select name from tenants")).containsExactly("Acme");
        assertThat(query(ACME, BOB, "select email from users where email = 'carol@example.com'"))
                .isEmpty();
    }

    @Test
    void anInviteeSeesTheirOwnPendingInvitesFromOtherTenants() throws SQLException {
        assertThat(query(ACME, BOB, "select email || '@' || tenant_id from invitations"))
                .containsExactlyInAnyOrder("dave@example.com@" + ACME, "bob@example.com@" + GLOBEX);
    }

    @Test
    void writesCannotReachAnotherTenant() throws SQLException {
        assertThatThrownBy(() -> update(
                        ACME,
                        ALICE,
                        "insert into memberships (tenant_id, user_id, role) values ('%s', '%s', 'MEMBER')"
                                .formatted(GLOBEX, BOB)))
                .hasMessageContaining("row-level security");
        assertThat(update(ACME, ALICE, "update tenants set name = 'Hacked' where id = '%s'".formatted(GLOBEX)))
                .isZero();
        assertThat(update(ACME, ALICE, "delete from memberships where tenant_id = '%s'".formatted(GLOBEX)))
                .isZero();
        assertThat(update(ACME, ALICE, "delete from invitations where tenant_id = '%s'".formatted(GLOBEX)))
                .isZero();
    }

    @Test
    void usersCanOnlyChangeTheirOwnAccount() throws SQLException {
        assertThat(update(ACME, ALICE, "update users set display_name = 'B' where id = '%s'".formatted(BOB)))
                .isZero();
        assertThat(update(ACME, ALICE, "update users set display_name = 'Alice' where id = '%s'".formatted(ALICE)))
                .isOne();
    }

    @Test
    void creatingATenantRequiresASignedInUser() {
        assertThatThrownBy(() -> update(null, null, "insert into tenants (name) values ('Anonymous')"))
                .hasMessageContaining("row-level security");
    }

    @Test
    void preSignInLookupsWorkWithoutASession() throws SQLException {
        assertThat(query(null, null, "select id from auth_account_by_email('Alice@Example.com')"))
                .containsExactly(ALICE.toString());
        assertThat(query(
                        null,
                        null,
                        "select tenant_name || ':' || email from invitation_by_token_hash('hash-acme-dave')"))
                .containsExactly("Acme:dave@example.com");
        assertThat(query(null, null, "select id from invitation_by_token_hash('no-such-hash')"))
                .isEmpty();
    }

    @Test
    void usersSeeOnlyTheirOwnSignInSessionsAndRefreshTokens() throws SQLException {
        // Sharing a tenant doesn't share sign-ins.
        assertThat(query(ACME, ALICE, "select user_id from sign_in_sessions")).containsExactly(ALICE.toString());
        assertThat(query(ACME, ALICE, "select token_hash from refresh_tokens")).containsExactly("hash-alice-refresh");
        assertThat(query(null, null, "select id from sign_in_sessions")).isEmpty();
        assertThat(update(
                        ACME,
                        ALICE,
                        "update sign_in_sessions set revoked_at = now() where id = '%s'".formatted(BOB_SESSION)))
                .isZero();
    }

    @Test
    void documentsAreVisibleOnlyInTheirTenant() throws SQLException {
        // Alice belongs to both tenants, but a token for Acme shows only Acme's documents.
        assertThat(query(ACME, ALICE, "select filename from documents")).containsExactly("acme.pdf");
        assertThat(query(GLOBEX, ALICE, "select filename from documents")).containsExactly("globex.pdf");
        assertThat(query(null, ALICE, "select filename from documents")).isEmpty();
        assertThat(update(ACME, ALICE, "update documents set status = 'FAILED' where filename = 'globex.pdf'"))
                .isZero();
        assertThatThrownBy(() -> update(ACME, ALICE, """
                        insert into documents (id, tenant_id, filename, content_type, size_bytes, content_hash,
                                               storage_key, status, created_at, updated_at)
                        values (gen_random_uuid(), '%s', 'x.pdf', 'application/pdf', 1, repeat('b', 64), 'k', 'UPLOADED', now(), now())
                        """.formatted(GLOBEX))).hasMessageContaining("row-level security");
    }

    @Test
    void outboxEventsCanOnlyBeWrittenForTheCurrentTenantAndNotReadBack() throws SQLException {
        var insert = """
                insert into outbox_events (id, tenant_id, aggregate_type, aggregate_id, event_type, payload, created_at)
                values (gen_random_uuid(), '%s', 'document', 'x', 'Test', '{}', now())
                """;
        assertThat(update(ACME, ALICE, insert.formatted(ACME))).isOne();
        assertThatThrownBy(() -> update(ACME, ALICE, insert.formatted(GLOBEX)))
                .hasMessageContaining("row-level security");
        try (var owner = ownerConnection();
                var statement = owner.createStatement()) {
            statement.executeUpdate(insert.formatted(ACME));
        }
        assertThat(query(ACME, ALICE, "select count(*) from outbox_events")).containsExactly("0");
        assertThat(query(null, null, "select purge_outbox_events(now() + interval '1 minute')"))
                .containsExactly("1");
    }

    @Test
    void refreshTokenOwnersCanBeFoundBeforeSignIn() throws SQLException {
        assertThat(query(null, null, "select user_id from refresh_token_owner('hash-bob-refresh')"))
                .containsExactly(BOB.toString());
        assertThat(query(null, null, "select user_id from refresh_token_owner('no-such-hash')"))
                .isEmpty();
    }

    /** Runs a query as the application role in a transaction scoped to a tenant and user. */
    private static List<String> query(UUID tenant, UUID user, String sql) throws SQLException {
        try (var app = appConnection()) {
            app.setAutoCommit(false);
            bindSession(app, tenant, user);
            var rows = new ArrayList<String>();
            try (var rs = app.createStatement().executeQuery(sql)) {
                while (rs.next()) {
                    rows.add(rs.getString(1));
                }
            }
            app.rollback();
            return rows;
        }
    }

    /** Runs a statement as the application role and rolls it back, so tests don't affect each other. */
    private static int update(UUID tenant, UUID user, String sql) throws SQLException {
        try (var app = appConnection()) {
            app.setAutoCommit(false);
            bindSession(app, tenant, user);
            try {
                return app.createStatement().executeUpdate(sql);
            } finally {
                app.rollback();
            }
        }
    }

    private static void bindSession(Connection app, UUID tenant, UUID user) throws SQLException {
        try (var statement = app.prepareStatement(
                "select set_config('app.tenant_id', ?, true), set_config('app.user_id', ?, true)")) {
            statement.setString(1, tenant == null ? "" : tenant.toString());
            statement.setString(2, user == null ? "" : user.toString());
            statement.execute();
        }
    }

    private static Connection ownerConnection() throws SQLException {
        return DriverManager.getConnection(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
    }

    private static Connection appConnection() throws SQLException {
        return DriverManager.getConnection(
                POSTGRES.getJdbcUrl(), TestcontainersConfiguration.APP_USER, TestcontainersConfiguration.APP_PASSWORD);
    }
}
