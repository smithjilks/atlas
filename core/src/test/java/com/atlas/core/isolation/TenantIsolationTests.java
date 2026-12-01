package com.atlas.core.isolation;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.TestcontainersConfiguration;
import com.jayway.jsonpath.JsonPath;
import java.nio.charset.StandardCharsets;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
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

/**
 * Tenant isolation over HTTP: with a token for one tenant, nothing in another tenant can be seen
 * or changed, whatever ids or headers the caller sends. Two tenants, Acme and Globex; Dana belongs
 * to both, as a member of Acme and the admin of Globex, so permissions must follow the token's
 * tenant rather than the user.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class TenantIsolationTests {

    private static final String PASSWORD = "correct horse battery";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    private UUID acme;
    private UUID globex;
    private Person alice; // Acme admin
    private Person carol; // Acme member
    private Person bob; // Globex admin
    private Person danaInAcme; // Acme member
    private Person danaInGlobex; // Globex admin, same account

    @BeforeEach
    void twoTenantsWithAnOverlappingUser() throws SQLException {
        var aliceAccount = signUp("alice");
        acme = id(post("/api/tenants", aliceAccount.token(), "{\"name\": \"Acme\"}"));
        alice = switchTo(aliceAccount, acme);

        var bobAccount = signUp("bob");
        globex = id(post("/api/tenants", bobAccount.token(), "{\"name\": \"Globex\"}"));
        bob = switchTo(bobAccount, globex);

        carol = switchTo(addTo(acme, signUp("carol"), "MEMBER"), acme);
        var dana = signUp("dana");
        addTo(acme, dana, "MEMBER");
        addTo(globex, dana, "ADMIN");
        danaInAcme = switchTo(dana, acme);
        danaInGlobex = switchTo(dana, globex);
    }

    @Test
    void memberListsShowOnlyTheTokensTenant() {
        assertThat(memberIds(alice)).containsExactlyInAnyOrder(alice.id(), carol.id(), danaInAcme.id());
        assertThat(memberIds(bob)).containsExactlyInAnyOrder(bob.id(), danaInGlobex.id());
        // Dana can see her own memberships in both tenants (to switch); a member list must still
        // show only the token's tenant, once each.
        assertThat(memberIds(danaInAcme)).containsExactlyInAnyOrder(alice.id(), carol.id(), danaInAcme.id());
        assertThat(memberIds(danaInGlobex)).containsExactlyInAnyOrder(bob.id(), danaInGlobex.id());
    }

    @Test
    void tenantListsShowOnlyTheUsersOwnTenants() {
        assertThat(tenantIds(alice)).containsExactly(acme);
        assertThat(tenantIds(bob)).containsExactly(globex);
        assertThat(tenantIds(danaInAcme)).containsExactlyInAnyOrder(acme, globex);
    }

    @Test
    void invitationsOfAnotherTenantCannotBeSeenResentOrCancelled() {
        var invitation = id(post("/api/invitations", alice.token(), invite("acme-only")));

        assertThat(get("/api/invitations", bob.token()))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .isEmpty();
        assertThat(post("/api/invitations/%s/resend".formatted(invitation), bob.token(), "{}"))
                .hasStatus(HttpStatus.NOT_FOUND);
        assertThat(delete("/api/invitations/" + invitation, bob.token())).hasStatus(HttpStatus.NOT_FOUND);

        assertThat(get("/api/invitations", alice.token()))
                .bodyJson()
                .extractingPath("$[0].id")
                .isEqualTo(invitation.toString());
    }

    @Test
    void membersOfAnotherTenantCannotBeChangedOrRemoved() {
        assertThat(patch("/api/members/" + carol.id(), bob.token(), "{\"role\": \"ADMIN\"}"))
                .hasStatus(HttpStatus.NOT_FOUND);
        assertThat(delete("/api/members/" + carol.id(), bob.token())).hasStatus(HttpStatus.NOT_FOUND);

        assertThat(get("/api/auth/session", carol.token()))
                .bodyJson()
                .extractingPath("$.tenant.role")
                .isEqualTo("MEMBER");
    }

    @Test
    void anAdminElsewhereHasOnlyTheirRoleHere() {
        assertThat(post("/api/invitations", danaInAcme.token(), invite("from-dana")))
                .hasStatus(HttpStatus.FORBIDDEN);
        assertThat(patch("/api/members/" + carol.id(), danaInAcme.token(), "{\"role\": \"ADMIN\"}"))
                .hasStatus(HttpStatus.FORBIDDEN);
        assertThat(delete("/api/members/" + carol.id(), danaInAcme.token())).hasStatus(HttpStatus.FORBIDDEN);

        assertThat(post("/api/invitations", danaInGlobex.token(), invite("from-dana")))
                .hasStatus(HttpStatus.CREATED);
    }

    @Test
    void sharedMembersCanOnlyBeManagedInTheTenantDoingIt() {
        assertThat(patch("/api/members/" + danaInAcme.id(), bob.token(), "{\"role\": \"EDITOR\"}"))
                .hasStatusOk();

        assertThat(get("/api/auth/session", danaInAcme.token()))
                .bodyJson()
                .extractingPath("$.tenant.role")
                .isEqualTo("MEMBER");
        assertThat(get("/api/auth/session", danaInGlobex.token()))
                .bodyJson()
                .extractingPath("$.tenant.role")
                .isEqualTo("EDITOR");
    }

    @Test
    void removalFromOneTenantLeavesTheOtherUntouched() {
        assertThat(delete("/api/members/" + danaInAcme.id(), alice.token())).hasStatus(HttpStatus.NO_CONTENT);

        assertThat(get("/api/members", danaInAcme.token())).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(get("/api/members", danaInGlobex.token())).hasStatusOk();
        assertThat(tenantIds(signIn(danaInGlobex))).containsExactly(globex);
    }

    @Test
    void identityHeadersFromTheClientAreIgnored() {
        var result = mvc.get()
                .uri("/api/members")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + alice.token())
                .header("X-Tenant-Id", globex.toString())
                .header("X-User-Id", bob.id().toString())
                .exchange();

        assertThat(result).hasStatusOk();
        assertThat(ids(result, "$[*].userId")).containsExactlyInAnyOrder(alice.id(), carol.id(), danaInAcme.id());
    }

    @Test
    void aTokenEditedToNameAnotherTenantIsRejected() {
        var parts = alice.token().split("\\.");
        var claims = new String(Base64.getUrlDecoder().decode(parts[1]), StandardCharsets.UTF_8)
                .replace(acme.toString(), globex.toString());
        var forged = parts[0] + "."
                + Base64.getUrlEncoder().withoutPadding().encodeToString(claims.getBytes(StandardCharsets.UTF_8))
                + "." + parts[2];

        assertThat(get("/api/members", forged)).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void switchingToATenantYouDontBelongToIsRefused() {
        assertThat(post("/api/auth/switch-tenant", carol.token(), "{\"tenantId\": \"%s\"}".formatted(globex)))
                .hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void aTokenWithoutATenantReachesNoTenantData() {
        var newcomer = signUp("newcomer");

        var members = get("/api/members", newcomer.token());
        assertThat(members).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(members).bodyJson().extractingPath("$.reason").isEqualTo("NO_TENANT");
        assertThat(get("/api/invitations", newcomer.token())).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(delete("/api/members/me", newcomer.token())).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(delete("/api/members/" + carol.id(), newcomer.token())).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(get("/api/tenants", newcomer.token()))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .isEmpty();
    }

    // --- helpers --------------------------------------------------------------------------------

    record Person(UUID id, String email, String token) {}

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

    private Person signIn(Person person) {
        var result = mvc.post()
                .uri("/api/auth/sign-in")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"password\": \"%s\"}".formatted(person.email(), PASSWORD))
                .exchange();
        return new Person(person.id(), person.email(), accessToken(result));
    }

    private Person switchTo(Person person, UUID tenantId) {
        var result = post("/api/auth/switch-tenant", person.token(), "{\"tenantId\": \"%s\"}".formatted(tenantId));
        assertThat(result).hasStatusOk();
        return new Person(person.id(), person.email(), accessToken(result));
    }

    /** Adds a membership directly, as the database owner, to keep the setup short. */
    private Person addTo(UUID tenantId, Person person, String role) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement()) {
            statement.executeUpdate("insert into memberships (tenant_id, user_id, role) values ('%s', '%s', '%s')"
                    .formatted(tenantId, person.id(), role));
        }
        return person;
    }

    private List<UUID> memberIds(Person person) {
        return ids(get("/api/members", person.token()), "$[*].userId");
    }

    private List<UUID> tenantIds(Person person) {
        return ids(get("/api/tenants", person.token()), "$[*].id");
    }

    private static String invite(String name) {
        return "{\"email\": \"%s-%s@example.com\", \"role\": \"MEMBER\"}".formatted(name, UUID.randomUUID());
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
        return send(mvc.post().uri(uri), token, json);
    }

    private MvcTestResult patch(String uri, String token, String json) {
        return send(mvc.patch().uri(uri), token, json);
    }

    private static MvcTestResult send(MockMvcTester.MockMvcRequestBuilder request, String token, String json) {
        return request.header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private static List<UUID> ids(MvcTestResult result, String path) {
        assertThat(result).hasStatusOk();
        List<String> values = JsonPath.read(body(result), path);
        return values.stream().map(UUID::fromString).toList();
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
