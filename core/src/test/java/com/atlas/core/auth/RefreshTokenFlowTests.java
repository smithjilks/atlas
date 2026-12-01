package com.atlas.core.auth;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.TestcontainersConfiguration;
import com.atlas.core.auth.application.SignInSessions;
import com.jayway.jsonpath.JsonPath;
import java.nio.charset.StandardCharsets;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Base64;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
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
 * Refresh token rotation, reuse detection and sign-out over HTTP against real Postgres. The reuse
 * grace period is shortened so reuse can be shown without a long wait.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(properties = "atlas.auth.refresh-reuse-grace=2s")
@AutoConfigureMockMvc
class RefreshTokenFlowTests {

    private static final String PASSWORD = "correct horse battery";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    @Autowired
    SignInSessions signIns;

    @Test
    void signingInReturnsARefreshTokenThatRotates() {
        var signedUp = signUp(uniqueEmail("rotate"));
        var first = refreshToken(signedUp);
        assertThat(signedUp)
                .bodyJson()
                .extractingPath("$.refreshTokenExpiresAt")
                .isNotNull();

        var refreshed = refresh(first);

        assertThat(refreshed).hasStatusOk();
        assertThat(refreshToken(refreshed)).isNotEqualTo(first);
        assertThat(get("/api/auth/session", accessToken(refreshed))).hasStatusOk();
        assertThat(claim(accessToken(refreshed), "sid")).isEqualTo(claim(accessToken(signedUp), "sid"));
    }

    @Test
    void reusingARefreshTokenEndsTheSignIn() throws InterruptedException {
        var first = refreshToken(signUp(uniqueEmail("reuse")));
        var second = refreshToken(refresh(first));
        Thread.sleep(2_100);

        var reused = refresh(first);

        assertThat(reused).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(reused).bodyJson().extractingPath("$.reason").isEqualTo("SIGN_IN_AGAIN");
        // The copy and the original are both dead: whoever holds the latest token signs in again.
        assertThat(refresh(second)).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void concurrentRefreshesWithTheSameTokenAllSucceed() throws Exception {
        var token = refreshToken(signUp(uniqueEmail("concurrent")));
        var start = new CountDownLatch(1);
        var results = new ArrayList<Future<MvcTestResult>>();
        try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
            for (int i = 0; i < 4; i++) {
                results.add(executor.submit(() -> {
                    start.await();
                    return refresh(token);
                }));
            }
            start.countDown();
            for (var result : results) {
                var response = result.get();
                assertThat(response).hasStatusOk();
                assertThat(refresh(refreshToken(response))).hasStatusOk();
            }
        }
    }

    @Test
    void refreshingStaysInTheTenantSwitchedTo() {
        var signedUp = signUp(uniqueEmail("switch"));
        var token = accessToken(signedUp);
        post("/api/tenants", token, "{\"name\": \"First\"}");
        var second = id(post("/api/tenants", token, "{\"name\": \"Second\"}"));
        post("/api/auth/switch-tenant", token, "{\"tenantId\": \"%s\"}".formatted(second));

        var refreshed = refresh(refreshToken(signedUp));

        assertThat(refreshed).bodyJson().extractingPath("$.tenant.name").isEqualTo("Second");
        assertThat(claim(accessToken(refreshed), "tid")).isEqualTo(second.toString());
    }

    @Test
    void refreshingAfterRemovalMovesToAnotherTenant() throws SQLException {
        var signedUp = signUp(uniqueEmail("removed"));
        var token = accessToken(signedUp);
        var kept = id(post("/api/tenants", token, "{\"name\": \"Kept\"}"));
        var lost = id(post("/api/tenants", token, "{\"name\": \"Lost\"}"));
        post("/api/auth/switch-tenant", token, "{\"tenantId\": \"%s\"}".formatted(lost));
        asOwner("delete from memberships where tenant_id = '%s'".formatted(lost));

        var refreshed = refresh(refreshToken(signedUp));

        assertThat(refreshed).hasStatusOk();
        assertThat(refreshed).bodyJson().extractingPath("$.tenant.id").isEqualTo(kept.toString());
    }

    @Test
    void signingOutEndsTheSignIn() {
        var token = refreshToken(signUp(uniqueEmail("sign-out")));

        assertThat(signOut(token)).hasStatus(HttpStatus.NO_CONTENT);

        assertThat(refresh(token)).hasStatus(HttpStatus.UNAUTHORIZED);
        assertThat(signOut("not-a-real-token")).hasStatus(HttpStatus.NO_CONTENT);
    }

    @Test
    void eachSignInIsItsOwnSession() {
        var email = uniqueEmail("devices");
        var laptop = refreshToken(signUp(email));
        var phone = refreshToken(signIn(email));

        signOut(laptop);

        assertThat(refresh(phone)).hasStatusOk();
    }

    @Test
    void unknownRefreshTokensAreRejected() {
        assertThat(refresh("not-a-real-token")).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void endedSessionsArePurged() throws SQLException {
        var email = uniqueEmail("purged");
        var token = refreshToken(signUp(email));
        asOwner("update sign_in_sessions set expires_at = now() - interval '2 days'"
                + " where user_id = (select id from users where email = '%s')".formatted(email));

        assertThat(signIns.purgeEnded()).isPositive();

        assertThat(refresh(token)).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    private MvcTestResult signUp(String email) {
        return mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"Test User\", \"password\": \"%s\"}"
                        .formatted(email, PASSWORD))
                .exchange();
    }

    private MvcTestResult signIn(String email) {
        return mvc.post()
                .uri("/api/auth/sign-in")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"password\": \"%s\"}".formatted(email, PASSWORD))
                .exchange();
    }

    private MvcTestResult refresh(String refreshToken) {
        return mvc.post()
                .uri("/api/auth/refresh")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"refreshToken\": \"%s\"}".formatted(refreshToken))
                .exchange();
    }

    private MvcTestResult signOut(String refreshToken) {
        return mvc.post()
                .uri("/api/auth/sign-out")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"refreshToken\": \"%s\"}".formatted(refreshToken))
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

    private static String refreshToken(MvcTestResult result) {
        return JsonPath.read(body(result), "$.refreshToken");
    }

    private static UUID id(MvcTestResult result) {
        return UUID.fromString(JsonPath.read(body(result), "$.id"));
    }

    /** A claim from the token's payload; the signature is checked by the API, not here. */
    private static String claim(String jwt, String name) {
        var payload = new String(Base64.getUrlDecoder().decode(jwt.split("\\.")[1]), StandardCharsets.UTF_8);
        return JsonPath.read(payload, "$." + name);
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
