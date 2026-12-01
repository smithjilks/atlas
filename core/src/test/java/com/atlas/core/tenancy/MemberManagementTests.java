package com.atlas.core.tenancy;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.TestcontainersConfiguration;
import com.jayway.jsonpath.JsonPath;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Listing members, changing roles, removing people and leaving, including the last-admin rule. */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class MemberManagementTests {

    private static final String PASSWORD = "correct horse battery";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    @Test
    void everyoneInTheTenantSeesTheMemberList() throws SQLException {
        var team = Team.create(this, "Acme");
        var member = team.join("MEMBER");

        var list = get("/api/members", member.token());

        assertThat(list).hasStatusOk();
        assertThat(list).bodyJson().extractingPath("$").asArray().hasSize(2);
        assertThat(list).bodyJson().extractingPath("$[0].role").isEqualTo("ADMIN");
        assertThat(list).bodyJson().extractingPath("$[1].email").isEqualTo(member.email());
    }

    @Test
    void aRoleChangeAppliesOnTheNextRequest() throws SQLException {
        var team = Team.create(this, "Globex");
        var member = team.join("MEMBER");
        assertThat(post("/api/invitations", member.token(), invite())).hasStatus(HttpStatus.FORBIDDEN);

        var changed = patch("/api/members/" + member.id(), team.admin().token(), "{\"role\": \"ADMIN\"}");

        assertThat(changed).hasStatusOk();
        assertThat(changed).bodyJson().extractingPath("$.role").isEqualTo("ADMIN");
        assertThat(post("/api/invitations", member.token(), invite())).hasStatus(HttpStatus.CREATED);
    }

    @Test
    void onlyPeopleWhoManageMembersCanChangeOrRemoveThem() throws SQLException {
        var team = Team.create(this, "Initech");
        var editor = team.join("EDITOR");
        var member = team.join("MEMBER");

        assertThat(patch("/api/members/" + member.id(), editor.token(), "{\"role\": \"EDITOR\"}"))
                .hasStatus(HttpStatus.FORBIDDEN);
        assertThat(delete("/api/members/" + member.id(), editor.token())).hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void aRemovedMemberLosesAccessImmediately() throws SQLException {
        var team = Team.create(this, "Umbrella");
        var member = team.join("EDITOR");

        assertThat(delete("/api/members/" + member.id(), team.admin().token())).hasStatus(HttpStatus.NO_CONTENT);

        assertThat(get("/api/members", member.token())).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(get("/api/members", team.admin().token()))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .hasSize(1);
    }

    @Test
    void aMemberCanLeave() throws SQLException {
        var team = Team.create(this, "Hooli");
        var member = team.join("MEMBER");

        assertThat(delete("/api/members/me", member.token())).hasStatus(HttpStatus.NO_CONTENT);

        assertThat(get("/api/members", member.token())).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void theLastAdminCannotBeDemotedRemovedOrLeave() throws SQLException {
        var team = Team.create(this, "Stark");
        var admin = team.admin();

        var demoted = patch("/api/members/" + admin.id(), admin.token(), "{\"role\": \"MEMBER\"}");
        assertThat(demoted).hasStatus(HttpStatus.CONFLICT);
        assertThat(demoted).bodyJson().extractingPath("$.reason").isEqualTo("LAST_ADMIN");
        assertThat(delete("/api/members/" + admin.id(), admin.token())).hasStatus(HttpStatus.CONFLICT);
        assertThat(delete("/api/members/me", admin.token())).hasStatus(HttpStatus.CONFLICT);
    }

    @Test
    void anAdminCanStepDownOnceAnotherAdminExists() throws SQLException {
        var team = Team.create(this, "Wayne");
        team.join("ADMIN");
        var admin = team.admin();

        assertThat(patch("/api/members/" + admin.id(), admin.token(), "{\"role\": \"EDITOR\"}"))
                .hasStatusOk();
        assertThat(post("/api/invitations", admin.token(), invite())).hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void twoAdminsDemotingEachOtherAtOnceLeaveOneAdmin() throws Exception {
        var team = Team.create(this, "Cyberdyne");
        var first = team.admin();
        var second = team.join("ADMIN");

        Callable<Integer> demoteSecond =
                () -> patch("/api/members/" + second.id(), first.token(), "{\"role\": \"MEMBER\"}")
                        .getResponse()
                        .getStatus();
        Callable<Integer> demoteFirst =
                () -> patch("/api/members/" + first.id(), second.token(), "{\"role\": \"MEMBER\"}")
                        .getResponse()
                        .getStatus();
        try (var executor = Executors.newFixedThreadPool(2)) {
            var a = executor.submit(demoteSecond);
            var b = executor.submit(demoteFirst);
            // Either one wins and the other hits the last-admin rule, or the loser's token has
            // already lost MEMBERS_MANAGE; never both succeed.
            assertThat(java.util.List.of(a.get(), b.get())).containsOnlyOnce(200);
        }
        var admins = countAdmins(team.tenantId());
        assertThat(admins).isEqualTo(1);
    }

    @Test
    void peopleInOtherTenantsCannotBeManaged() throws SQLException {
        var team = Team.create(this, "Tyrell");
        var member = team.join("MEMBER");
        var other = Team.create(this, "Weyland");

        assertThat(patch("/api/members/" + member.id(), other.admin().token(), "{\"role\": \"ADMIN\"}"))
                .hasStatus(HttpStatus.NOT_FOUND);
        assertThat(delete("/api/members/" + member.id(), other.admin().token())).hasStatus(HttpStatus.NOT_FOUND);
    }

    // --- fixtures -------------------------------------------------------------------------------

    record Person(UUID id, String email, String token) {}

    /** A tenant with its admin; others are added straight to the database, as owner, for brevity. */
    record Team(MemberManagementTests tests, UUID tenantId, Person admin) {

        static Team create(MemberManagementTests tests, String name) {
            var admin = tests.signUp("admin");
            var tenantId = id(tests.post("/api/tenants", admin.token(), "{\"name\": \"%s\"}".formatted(name)));
            return new Team(tests, tenantId, tests.switchTo(admin, tenantId));
        }

        Person join(String role) throws SQLException {
            var person = tests.signUp(role.toLowerCase());
            tests.asOwner("insert into memberships (tenant_id, user_id, role) values ('%s', '%s', '%s')"
                    .formatted(tenantId, person.id(), role));
            return tests.switchTo(person, tenantId);
        }
    }

    private Person signUp(String name) {
        var email = name + "-" + UUID.randomUUID() + "@example.com";
        var result = mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"%s\", \"password\": \"%s\"}"
                        .formatted(email, name, PASSWORD))
                .exchange();
        return new Person(UUID.fromString(JsonPath.read(body(result), "$.user.id")), email, accessToken(result));
    }

    private Person switchTo(Person person, UUID tenantId) {
        var result = post("/api/auth/switch-tenant", person.token(), "{\"tenantId\": \"%s\"}".formatted(tenantId));
        return new Person(person.id(), person.email(), accessToken(result));
    }

    private static String invite() {
        return "{\"email\": \"%s\", \"role\": \"MEMBER\"}".formatted("friend-" + UUID.randomUUID() + "@example.com");
    }

    private MvcTestResult get(String uri, String token) {
        return mvc.get()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange();
    }

    private MvcTestResult delete(String uri, String token) {
        return mvc.delete()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange();
    }

    private MvcTestResult post(String uri, String token, String json) {
        return mvc.post()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private MvcTestResult patch(String uri, String token, String json) {
        return mvc.patch()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private void asOwner(String sql) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement()) {
            statement.executeUpdate(sql);
        }
    }

    private int countAdmins(UUID tenantId) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement();
                var rows = statement.executeQuery(
                        "select count(*) from memberships where role = 'ADMIN' and tenant_id = '%s'"
                                .formatted(tenantId))) {
            rows.next();
            return rows.getInt(1);
        }
    }

    private static String accessToken(MvcTestResult result) {
        return JsonPath.read(body(result), "$.accessToken");
    }

    private static UUID id(MvcTestResult result) {
        return UUID.fromString(JsonPath.read(body(result), "$.id"));
    }

    private static String body(MvcTestResult result) {
        try {
            return result.getResponse().getContentAsString();
        } catch (java.io.UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }
}
