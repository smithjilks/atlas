package com.atlas.gateway;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Collectors;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

/**
 * The gateway in front of a stand-in for core: a JDK HTTP server that publishes a test key set and
 * echoes the identity headers it receives. Proves the gateway verifies tokens against the
 * published keys and passes on only verified identities.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class JwtGatewayTests {

    private static final RSAKey CORE_KEY = generateKey();
    private static final RSAKey OTHER_KEY = generateKey();
    private static final AtomicInteger FORWARDED = new AtomicInteger();
    private static final HttpServer CORE = startCore();

    @LocalServerPort
    int port;

    WebTestClient client;

    @DynamicPropertySource
    static void routeToStandInCore(DynamicPropertyRegistry registry) {
        registry.add(
                "spring.cloud.discovery.client.simple.instances.core[0].uri",
                () -> "http://localhost:" + CORE.getAddress().getPort());
    }

    @AfterAll
    static void stopCore() {
        CORE.stop(0);
    }

    @BeforeEach
    void setUp() {
        client =
                WebTestClient.bindToServer().baseUrl("http://localhost:" + port).build();
        FORWARDED.set(0);
    }

    @Test
    void aValidTokenIsForwardedWithTheVerifiedIdentity() {
        var user = UUID.randomUUID();
        var tenant = UUID.randomUUID();

        client.get()
                .uri("/api/echo")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token(CORE_KEY, user, tenant, "atlas", Instant.now()))
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .isEqualTo("user=" + user + ";tenant=" + tenant);
    }

    @Test
    void identityHeadersFromTheClientAreReplaced() {
        var user = UUID.randomUUID();

        client.get()
                .uri("/api/echo")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token(CORE_KEY, user, null, "atlas", Instant.now()))
                .header("X-Tenant-Id", UUID.randomUUID().toString())
                .header("X-User-Id", UUID.randomUUID().toString())
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .isEqualTo("user=" + user + ";tenant=");
    }

    @Test
    void requestsWithoutATokenStopAtTheGateway() {
        client.get().uri("/api/echo").exchange().expectStatus().isUnauthorized();
        assertNothingForwarded();
    }

    @Test
    void tokensSignedWithAnotherKeyAreRejected() {
        expectRejected(token(OTHER_KEY, UUID.randomUUID(), null, "atlas", Instant.now()));
    }

    @Test
    void expiredTokensAreRejected() {
        expectRejected(
                token(CORE_KEY, UUID.randomUUID(), null, "atlas", Instant.now().minusSeconds(3600)));
    }

    @Test
    void tokensFromAnotherIssuerAreRejected() {
        expectRejected(token(CORE_KEY, UUID.randomUUID(), null, "someone-else", Instant.now()));
    }

    @Test
    void signingInNeedsNoToken() {
        client.post()
                .uri("/api/auth/sign-in")
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{}")
                .exchange()
                .expectStatus()
                .isOk();
    }

    /** The access token has usually expired by the time the client refreshes or signs out. */
    @ParameterizedTest
    @ValueSource(strings = {"/api/auth/refresh", "/api/auth/sign-out"})
    void refreshingAndSigningOutNeedNoToken(String path) {
        client.post()
                .uri(path)
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{}")
                .exchange()
                .expectStatus()
                .isOk();
    }

    @Test
    void readingAnInviteLinkNeedsNoToken() {
        client.post()
                .uri("/api/invitations/lookup")
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{}")
                .exchange()
                .expectStatus()
                .isOk();
    }

    @Test
    void spoofedIdentityHeadersNeverReachCoreOnOpenRoutes() {
        client.post()
                .uri("/api/auth/sign-in")
                .header("X-User-Id", UUID.randomUUID().toString())
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{}")
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .isEqualTo("user=;tenant=");
    }

    private void expectRejected(String token) {
        client.get()
                .uri("/api/echo")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange()
                .expectStatus()
                .isUnauthorized();
        assertNothingForwarded();
    }

    private static void assertNothingForwarded() {
        if (FORWARDED.get() != 0) {
            throw new AssertionError("Request reached core: " + FORWARDED.get());
        }
    }

    private static String token(RSAKey key, UUID user, UUID tenant, String issuer, Instant issuedAt) {
        var claims = new JWTClaimsSet.Builder()
                .issuer(issuer)
                .subject(user.toString())
                .issueTime(Date.from(issuedAt))
                .expirationTime(Date.from(issuedAt.plusSeconds(900)));
        if (tenant != null) {
            claims.claim("tid", tenant.toString());
        }
        var jwt = new SignedJWT(
                new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(key.getKeyID()).build(), claims.build());
        try {
            jwt.sign(new RSASSASigner(key));
        } catch (JOSEException e) {
            throw new IllegalStateException(e);
        }
        return jwt.serialize();
    }

    private static RSAKey generateKey() {
        try {
            return new RSAKeyGenerator(2048).keyIDFromThumbprint(true).generate();
        } catch (JOSEException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Publishes CORE_KEY at /.well-known/jwks.json and echoes identity headers for /api/**. */
    private static HttpServer startCore() {
        try {
            var server = HttpServer.create(new InetSocketAddress("localhost", 0), 0);
            var jwks = new JWKSet(CORE_KEY.toPublicJWK()).toString();
            server.createContext("/.well-known/jwks.json", exchange -> respond(exchange, jwks));
            server.createContext("/api/", exchange -> {
                FORWARDED.incrementAndGet();
                var headers = exchange.getRequestHeaders();
                var body = "user="
                        + headers.getOrDefault("X-User-Id", List.of()).stream().collect(Collectors.joining(","))
                        + ";tenant="
                        + headers.getOrDefault("X-Tenant-Id", List.of()).stream()
                                .collect(Collectors.joining(","));
                respond(exchange, body);
            });
            server.start();
            return server;
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void respond(HttpExchange exchange, String body) throws IOException {
        var bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(200, bytes.length);
        try (var out = exchange.getResponseBody()) {
            out.write(bytes);
        }
    }
}
