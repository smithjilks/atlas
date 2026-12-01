package com.atlas.core.auth;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.TestcontainersConfiguration;
import com.jayway.jsonpath.JsonPath;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.UUID;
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

/** Sign-up, tenants, switching and per-request membership checks, over HTTP against real Postgres. */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class AuthFlowTests {

    private static final String PASSWORD = "correct horse battery";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    @Test
    void signUpReturnsATokenNotYetScopedToATenant() {
        var result = signUp(uniqueEmail("new"));

        assertThat(result).hasStatus(HttpStatus.CREATED);
        assertThat(result).bodyJson().extractingPath("$.tokenType").isEqualTo("Bearer");
        assertThat(result).bodyJson().doesNotHavePath("$.tenant");
        assertThat(result).bodyJson().extractingPath("$.tenants").asArray().isEmpty();
    }

    @Test
    void theCreatorOfATenantIsItsAdmin() {
        var token = accessToken(signUp(uniqueEmail("creator")));

        var created = post("/api/tenants", token, "{\"name\": \"Acme\"}");
        assertThat(created).hasStatus(HttpStatus.CREATED);
        assertThat(created).bodyJson().extractingPath("$.role").isEqualTo("ADMIN");

        var tenantToken = accessToken(switchTo(token, id(created)));
        var session = get("/api/auth/session", tenantToken);
        assertThat(session).hasStatusOk();
        assertThat(session).bodyJson().extractingPath("$.tenant.name").isEqualTo("Acme");
        assertThat(session)
                .bodyJson()
                .extractingPath("$.tenant.permissions")
                .asArray()
                .contains("MEMBERS_MANAGE", "DOCUMENTS_WRITE");
    }

    @Test
    void signInStartsInTheTenantUsedLast() {
        var email = uniqueEmail("returning");
        var token = accessToken(signUp(email));
        post("/api/tenants", token, "{\"name\": \"First\"}");
        var second = id(post("/api/tenants", token, "{\"name\": \"Second\"}"));
        switchTo(token, second);

        var signedIn = signIn(email, PASSWORD);

        assertThat(signedIn).hasStatusOk();
        assertThat(signedIn).bodyJson().extractingPath("$.tenant.name").isEqualTo("Second");
        assertThat(signedIn).bodyJson().extractingPath("$.tenants").asArray().hasSize(2);
    }

    @Test
    void aWrongPasswordAndAnUnknownEmailGetTheSameAnswer() {
        var email = uniqueEmail("guarded");
        signUp(email);

        var wrongPassword = signIn(email, "not the password");
        var unknownEmail = signIn(uniqueEmail("nobody"), PASSWORD);

        assertThat(wrongPassword).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(unknownEmail).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(body(wrongPassword)).isEqualTo(body(unknownEmail));
    }

    @Test
    void anEmailCanOnlyRegisterOnceRegardlessOfCase() {
        var email = uniqueEmail("once");
        signUp(email);

        assertThat(signUp(email.toUpperCase())).hasStatus(HttpStatus.CONFLICT);
    }

    @Test
    void shortPasswordsAreRejected() {
        var result = mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"Short\", \"password\": \"short\"}"
                        .formatted(uniqueEmail("short")))
                .exchange();

        assertThat(result).hasStatus(HttpStatus.BAD_REQUEST);
    }

    @Test
    void nobodyCanSwitchToATenantTheyDontBelongTo() {
        var owner = accessToken(signUp(uniqueEmail("owner")));
        var tenant = id(post("/api/tenants", owner, "{\"name\": \"Private\"}"));
        var outsider = accessToken(signUp(uniqueEmail("outsider")));

        assertThat(switchTo(outsider, tenant)).hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void removingAMemberEndsTheirAccessOnTheNextRequest() throws SQLException {
        var admin = accessToken(signUp(uniqueEmail("admin")));
        var tenant = id(post("/api/tenants", admin, "{\"name\": \"Revocable\"}"));
        var memberSignUp = signUp(uniqueEmail("member"));
        var member = UUID.fromString(JsonPath.read(body(memberSignUp), "$.user.id"));
        asOwner("insert into memberships (tenant_id, user_id, role) values ('%s', '%s', 'MEMBER')"
                .formatted(tenant, member));
        var memberToken = accessToken(switchTo(accessToken(memberSignUp), tenant));
        assertThat(get("/api/auth/session", memberToken)).hasStatusOk();

        asOwner("delete from memberships where tenant_id = '%s' and user_id = '%s'".formatted(tenant, member));

        assertThat(get("/api/auth/session", memberToken)).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void protectedEndpointsNeedAToken() {
        assertThat(mvc.get().uri("/api/tenants").exchange()).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(get("/api/tenants", "not-a-jwt")).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void publicKeysArePublished() {
        var keys = mvc.get().uri("/.well-known/jwks.json").exchange();

        assertThat(keys).hasStatusOk();
        assertThat(keys).bodyJson().extractingPath("$.keys[0].kty").isEqualTo("RSA");
        assertThat(keys).bodyJson().doesNotHavePath("$.keys[0].d");
    }

    private MvcTestResult signUp(String email) {
        return mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"Test User\", \"password\": \"%s\"}"
                        .formatted(email, PASSWORD))
                .exchange();
    }

    private MvcTestResult signIn(String email, String password) {
        return mvc.post()
                .uri("/api/auth/sign-in")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"password\": \"%s\"}".formatted(email, password))
                .exchange();
    }

    private MvcTestResult switchTo(String token, UUID tenantId) {
        return post("/api/auth/switch-tenant", token, "{\"tenantId\": \"%s\"}".formatted(tenantId));
    }

    private MvcTestResult post(String uri, String token, String json) {
        return mvc.post()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private MvcTestResult get(String uri, String token) {
        return mvc.get()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange();
    }

    private void asOwner(String sql) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement()) {
            statement.executeUpdate(sql);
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

    private static String uniqueEmail(String name) {
        return name + "-" + UUID.randomUUID() + "@example.com";
    }
}
