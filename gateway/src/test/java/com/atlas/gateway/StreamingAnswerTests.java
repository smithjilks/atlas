package com.atlas.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Streamed answers cross the gateway as server-sent events, one by one rather than buffered, and a
 * client that hangs up closes the request to the AI service.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {"ATLAS_QUERY_RATE_PER_SECOND=100", "ATLAS_QUERY_BURST=100"})
class StreamingAnswerTests {

    private static final StandIns.Server CORE = StandIns.core();
    private static final StreamingAi AI = new StreamingAi();
    private static final HttpClient HTTP = HttpClient.newHttpClient();

    @LocalServerPort
    int port;

    @DynamicPropertySource
    static void routeToStandIns(DynamicPropertyRegistry registry) {
        registry.add("spring.cloud.discovery.client.simple.instances.core[0].uri", CORE::url);
        registry.add("spring.cloud.discovery.client.simple.instances.ai-service[0].uri", AI::url);
    }

    @AfterAll
    static void stop() {
        CORE.stop();
        AI.http.stop(0);
    }

    @Test
    void eventsArriveAsTheyAreSentNotWhenTheAnswerEnds() throws Exception {
        AI.reset();
        try (var lines = ask().body()) {
            var iterator = lines.iterator();

            // The stand-in holds back the rest of the answer until the client has the first event.
            assertThat(iterator.next()).isEqualTo("event: token");
            assertThat(iterator.next()).isEqualTo("data: {\"text\":\"Leave \"}");
            AI.firstEventSeen.countDown();

            var rest = new StringBuilder();
            iterator.forEachRemaining(line -> rest.append(line).append('\n'));
            assertThat(rest.toString())
                    .contains("data: {\"text\":\"is 25 days [1].\"}")
                    .endsWith("event: citations\ndata: {\"answer\":\"Leave is 25 days [1].\"}\n\n");
        }
        assertThat(AI.headers).contains("x-user-id=").contains("x-tenant-id=");
    }

    @Test
    void aClientThatHangsUpClosesTheRequestToTheAiService() throws Exception {
        AI.reset();
        var response = ask();
        var iterator = response.body().iterator();
        assertThat(iterator.next()).isEqualTo("event: token");

        response.body().close();
        AI.firstEventSeen.countDown();

        assertThat(AI.disconnected.await(10, TimeUnit.SECONDS))
                .as("the AI service sees the disconnect")
                .isTrue();
    }

    private HttpResponse<java.util.stream.Stream<String>> ask() throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api/query/stream"))
                .header("Authorization", "Bearer " + StandIns.token(UUID.randomUUID(), UUID.randomUUID()))
                .header("Content-Type", "application/json")
                .header("Accept", "text/event-stream")
                .POST(HttpRequest.BodyPublishers.ofString("{\"question\": \"How much leave?\"}"))
                .build();
        var response = HTTP.send(request, HttpResponse.BodyHandlers.ofLines());
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.headers().firstValue("content-type"))
                .hasValueSatisfying(type -> assertThat(type).startsWith("text/event-stream"));
        return response;
    }

    /** Sends one event, waits until the test has seen it, then keeps writing until done or cut off. */
    static final class StreamingAi {
        final HttpServer http;
        volatile CountDownLatch firstEventSeen = new CountDownLatch(1);
        volatile CountDownLatch disconnected = new CountDownLatch(1);
        volatile String headers = "";

        StreamingAi() {
            try {
                http = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            http.createContext("/api/query/stream", exchange -> {
                exchange.getRequestBody().readAllBytes();
                headers = exchange.getRequestHeaders().entrySet().stream()
                        .map(e -> e.getKey().toLowerCase() + "=" + e.getValue())
                        .reduce("", String::concat);
                exchange.getResponseHeaders().add("Content-Type", "text/event-stream");
                exchange.sendResponseHeaders(200, 0);
                var out = exchange.getResponseBody();
                try {
                    write(out, "event: token\ndata: {\"text\":\"Leave \"}\n\n");
                    firstEventSeen.await(10, TimeUnit.SECONDS);
                    // Keep writing; once the client has gone, a write fails within a few tries.
                    for (int i = 0; i < 50; i++) {
                        write(out, ": keep-alive\n\n");
                        Thread.sleep(50);
                    }
                    write(out, "event: token\ndata: {\"text\":\"is 25 days [1].\"}\n\n");
                    write(out, "event: citations\ndata: {\"answer\":\"Leave is 25 days [1].\"}\n\n");
                    out.close();
                } catch (IOException e) {
                    disconnected.countDown();
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            });
            http.start();
        }

        void reset() {
            firstEventSeen = new CountDownLatch(1);
            disconnected = new CountDownLatch(1);
        }

        String url() {
            return "http://localhost:" + http.getAddress().getPort();
        }

        private static void write(java.io.OutputStream out, String text) throws IOException {
            out.write(text.getBytes(StandardCharsets.UTF_8));
            out.flush();
        }
    }
}
