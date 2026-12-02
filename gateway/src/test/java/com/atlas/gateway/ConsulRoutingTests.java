package com.atlas.gateway;

import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.UUID;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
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
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.utility.DockerImageName;

/**
 * Routing through a real Consul: AI service instances register with an HTTP health check, as the
 * service does on startup, and the gateway only sends questions to instances whose check passes.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {
            "spring.cloud.consul.enabled=true",
            "spring.cloud.consul.discovery.register=false",
            "ATLAS_GATEWAY_INSTANCE_CACHE_TTL=1s",
            "ATLAS_QUERY_BURST=1000",
            "ATLAS_QUERY_RATE_PER_SECOND=1000"
        })
class ConsulRoutingTests {

    /** Same image as compose.yaml. */
    private static final GenericContainer<?> CONSUL = new GenericContainer<>(
                    DockerImageName.parse("hashicorp/consul:1.22.7"))
            .withCommand("agent", "-dev", "-client=0.0.0.0")
            // Consul's health checks reach the stand-in servers on this machine through the host gateway.
            .withExtraHost("host.docker.internal", "host-gateway")
            .withExposedPorts(8500)
            .waitingFor(Wait.forHttp("/v1/status/leader").forStatusCode(200));

    /** Where the gateway reaches the instances; Consul checks them at host.docker.internal. */
    private static final String HOST = "127.0.0.1";

    private static final StandIns.Server CORE = StandIns.core();
    private static final StandIns.Server HEALTHY = StandIns.aiService("healthy", 200);
    private static final StandIns.Server SECOND = StandIns.aiService("second", 200);
    private static final StandIns.Server UNHEALTHY = StandIns.aiService("unhealthy", 503);
    private static final HttpClient HTTP = HttpClient.newHttpClient();

    static {
        CONSUL.start();
        register("core", "core-1", CORE, false);
        register("ai-service", "healthy", HEALTHY, true);
        register("ai-service", "unhealthy", UNHEALTHY, true);
        // Polled on this thread: a poll thread would block on this class's unfinished initialisation.
        await().pollInSameThread()
                .atMost(Duration.ofSeconds(30))
                .until(() -> passing("ai-service").contains("\"healthy\"")
                        && !passing("ai-service").contains("\"unhealthy\""));
    }

    @LocalServerPort
    int port;

    WebTestClient client;

    @DynamicPropertySource
    static void consul(DynamicPropertyRegistry registry) {
        registry.add("spring.cloud.consul.host", CONSUL::getHost);
        registry.add("spring.cloud.consul.port", () -> CONSUL.getMappedPort(8500));
    }

    @AfterAll
    static void stop() {
        CORE.stop();
        HEALTHY.stop();
        SECOND.stop();
        UNHEALTHY.stop();
        CONSUL.stop();
    }

    @BeforeEach
    void setUp() {
        client = WebTestClient.bindToServer()
                .baseUrl("http://localhost:" + port)
                .responseTimeout(Duration.ofSeconds(20))
                .build();
    }

    @Test
    void anInstanceFailingItsHealthCheckGetsNoQuestions() {
        var before = HEALTHY.hits.get();

        for (int i = 0; i < 10; i++) {
            ask().expectStatus().isOk();
        }

        assertThat(UNHEALTHY.hits.get()).isZero();
        assertThat(HEALTHY.hits.get() - before).isEqualTo(10);
    }

    @Test
    void stoppingOneOfTwoHealthyInstancesDoesNotFailQuestions() {
        register("ai-service", "second", SECOND, true);
        await().atMost(Duration.ofSeconds(20)).until(() -> passing("ai-service").contains("\"second\""));
        await().atMost(Duration.ofSeconds(20)).until(() -> {
            ask().expectStatus().isOk();
            return SECOND.hits.get() > 0;
        });

        SECOND.stop();

        for (int i = 0; i < 20; i++) {
            ask().expectStatus().isOk();
        }
    }

    private WebTestClient.ResponseSpec ask() {
        return client.post()
                .uri("/api/query")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + StandIns.token(UUID.randomUUID(), UUID.randomUUID()))
                .contentType(MediaType.APPLICATION_JSON)
                .bodyValue("{\"question\": \"hi\"}")
                .exchange();
    }

    private static void register(String service, String id, StandIns.Server server, boolean httpCheck) {
        var check = httpCheck
                ? ", \"Check\": {\"HTTP\": \"http://host.docker.internal:%d/health\", \"Interval\": \"1s\", \"Timeout\": \"1s\"}"
                        .formatted(server.port())
                : "";
        var body = "{\"ID\": \"%s\", \"Name\": \"%s\", \"Address\": \"%s\", \"Port\": %d%s}"
                .formatted(id, service, HOST, server.port(), check);
        send(HttpRequest.newBuilder(consul("/v1/agent/service/register"))
                .PUT(HttpRequest.BodyPublishers.ofString(body))
                .build());
    }

    private static String passing(String service) {
        return send(HttpRequest.newBuilder(consul("/v1/health/service/" + service + "?passing=true"))
                .build());
    }

    private static URI consul(String path) {
        return URI.create("http://" + CONSUL.getHost() + ":" + CONSUL.getMappedPort(8500) + path);
    }

    private static String send(HttpRequest request) {
        try {
            var response = HTTP.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() >= 300) {
                throw new IllegalStateException("Consul answered " + response.statusCode() + ": " + response.body());
            }
            return response.body();
        } catch (java.io.IOException e) {
            throw new IllegalStateException(e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(e);
        }
    }
}
