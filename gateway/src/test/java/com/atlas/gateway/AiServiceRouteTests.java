package com.atlas.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.UUID;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

/** Questions go to the AI service with the caller's identity, within per-user and per-workspace limits. */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {
            "ATLAS_QUERY_RATE_PER_SECOND=1",
            "ATLAS_QUERY_BURST=3",
            "ATLAS_WORKSPACE_QUERY_RATE_PER_SECOND=1",
            "ATLAS_WORKSPACE_QUERY_BURST=5"
        })
class AiServiceRouteTests {

    private static final StandIns.Server CORE = StandIns.core();
    private static final StandIns.Server AI = StandIns.aiService("ai", 200);

    @LocalServerPort
    int port;

    WebTestClient client;

    @DynamicPropertySource
    static void routeToStandIns(DynamicPropertyRegistry registry) {
        registry.add("spring.cloud.discovery.client.simple.instances.core[0].uri", CORE::url);
        registry.add("spring.cloud.discovery.client.simple.instances.ai-service[0].uri", AI::url);
    }

    @AfterAll
    static void stop() {
        CORE.stop();
        AI.stop();
    }

    @BeforeEach
    void setUp() {
        client =
                WebTestClient.bindToServer().baseUrl("http://localhost:" + port).build();
    }

    @Test
    void aQuestionGoesToTheAiServiceWithTheVerifiedIdentityAndToken() {
        var user = UUID.randomUUID();
        var tenant = UUID.randomUUID();

        var body = ask(StandIns.token(user, tenant))
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .returnResult()
                .getResponseBody();

        assertThat(body).isEqualTo("ai;user=" + user + ";tenant=" + tenant + ";token=true");
    }

    @Test
    void everythingElseUnderApiStillGoesToCore() {
        client.get()
                .uri("/api/documents")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + StandIns.token(UUID.randomUUID(), UUID.randomUUID()))
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .value(body -> assertThat(body).startsWith("core;"));
    }

    @Test
    void questionsNeedASignedInUser() {
        client.post()
                .uri("/api/query")
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{\"question\": \"hi\"}")
                .exchange()
                .expectStatus()
                .isUnauthorized();
    }

    @Test
    void eachUserGetsABurstOfQuestionsThenIsSlowedDown() {
        var busy = StandIns.token(UUID.randomUUID(), UUID.randomUUID());
        var other = StandIns.token(UUID.randomUUID(), UUID.randomUUID());

        var statuses = new java.util.ArrayList<Integer>();
        for (int i = 0; i < 6; i++) {
            statuses.add(ask(busy).returnResult(String.class).getStatus().value());
        }

        assertThat(statuses.subList(0, 3)).containsOnly(200);
        assertThat(statuses).contains(HttpStatus.TOO_MANY_REQUESTS.value());
        ask(other).expectStatus().isOk();
    }

    @Test
    void aWorkspaceSharesOneLimitAcrossItsMembers() {
        var workspace = UUID.randomUUID();
        var members = java.util.stream.IntStream.range(0, 4)
                .mapToObj(i -> StandIns.token(UUID.randomUUID(), workspace))
                .toList();

        var statuses = new java.util.ArrayList<Integer>();
        for (var member : members) {
            for (int i = 0; i < 2; i++) {
                statuses.add(ask(member).returnResult(String.class).getStatus().value());
            }
        }

        // Each member stays within their own burst of 3, but together they pass the workspace's 5.
        assertThat(statuses.subList(0, 5)).containsOnly(200);
        assertThat(statuses).contains(HttpStatus.TOO_MANY_REQUESTS.value());
        ask(StandIns.token(UUID.randomUUID(), UUID.randomUUID())).expectStatus().isOk();
    }

    private WebTestClient.ResponseSpec ask(String token) {
        return client.post()
                .uri("/api/query")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{\"question\": \"How much leave do we get?\"}")
                .exchange();
    }
}
