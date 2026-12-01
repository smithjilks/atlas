package com.atlas.core;

import com.jayway.jsonpath.JsonPath;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;

/** Reads the mail Mailpit caught, through its HTTP API. Sending is asynchronous, so reads wait. */
public class MailpitInbox {

    private static final Duration TIMEOUT = Duration.ofSeconds(15);

    private final String baseUrl;
    private final HttpClient http = HttpClient.newHttpClient();

    MailpitInbox(String baseUrl) {
        this.baseUrl = baseUrl;
    }

    /** Waits until at least {@code count} messages to the address have arrived; returns them newest first. */
    public List<Message> awaitMessages(String to, int count) {
        var deadline = Instant.now().plus(TIMEOUT);
        while (true) {
            var json = get("/api/v1/search?query=" + URLEncoder.encode("to:\"" + to + "\"", StandardCharsets.UTF_8));
            List<String> ids = JsonPath.read(json, "$.messages[*].ID");
            if (ids.size() >= count) {
                return ids.stream().map(this::message).toList();
            }
            if (Instant.now().isAfter(deadline)) {
                throw new AssertionError("Expected " + count + " message(s) to " + to + ", found " + ids.size());
            }
            sleep();
        }
    }

    public Message awaitMessage(String to) {
        return awaitMessages(to, 1).getFirst();
    }

    private Message message(String id) {
        var json = get("/api/v1/message/" + id);
        return new Message(
                JsonPath.read(json, "$.Subject"), JsonPath.read(json, "$.Text"), JsonPath.read(json, "$.HTML"));
    }

    private String get(String path) {
        try {
            var request =
                    HttpRequest.newBuilder(URI.create(baseUrl + path)).GET().build();
            return http.send(request, HttpResponse.BodyHandlers.ofString()).body();
        } catch (IOException e) {
            throw new IllegalStateException(e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(e);
        }
    }

    private static void sleep() {
        try {
            Thread.sleep(200);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(e);
        }
    }

    public record Message(String subject, String text, String html) {

        /** The token from the invite link in the plain-text part. */
        public String inviteToken() {
            var matcher = java.util.regex.Pattern.compile("/invite\\?token=([A-Za-z0-9_-]+)")
                    .matcher(text);
            if (!matcher.find()) {
                throw new AssertionError("No invite link in: " + text);
            }
            return matcher.group(1);
        }
    }
}
