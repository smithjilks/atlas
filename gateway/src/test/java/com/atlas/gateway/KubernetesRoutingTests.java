package com.atlas.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.UUID;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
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
 * The "k8s" profile: no Consul; core and the AI service are at the addresses CORE_URL and
 * AI_SERVICE_URL name (their Service DNS names in a cluster), for the routes and core's keys alike.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles({"test", "k8s"})
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class KubernetesRoutingTests {

    private static final StandIns.Server CORE = StandIns.core();
    private static final StandIns.Server AI = StandIns.aiService("ai", 200);

    @LocalServerPort
    int port;

    @DynamicPropertySource
    static void serviceAddresses(DynamicPropertyRegistry registry) {
        registry.add("CORE_URL", CORE::url);
        registry.add("AI_SERVICE_URL", AI::url);
    }

    @AfterAll
    static void stop() {
        CORE.stop();
        AI.stop();
    }

    @Test
    void questionsReachTheAiServiceAndTokensAreCheckedWithCoresKeys() {
        var user = UUID.randomUUID();
        var tenant = UUID.randomUUID();

        var body = WebTestClient.bindToServer()
                .baseUrl("http://localhost:" + port)
                .build()
                .post()
                .uri("/api/query")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + StandIns.token(user, tenant))
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{\"question\": \"hi\"}")
                .exchange()
                .expectStatus()
                .isOk()
                .expectBody(String.class)
                .returnResult()
                .getResponseBody();

        assertThat(body).startsWith("ai;user=" + user);
    }
}
