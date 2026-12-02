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
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

/** Signed tokens and small HTTP servers standing in for core and the AI service. */
final class StandIns {

    static final RSAKey CORE_KEY = generateKey();

    private StandIns() {}

    static String token(UUID user, UUID tenant) {
        var now = Instant.now();
        var claims = new JWTClaimsSet.Builder()
                .issuer("atlas")
                .subject(user.toString())
                .issueTime(Date.from(now))
                .expirationTime(Date.from(now.plusSeconds(900)))
                .claim("tid", tenant.toString())
                .build();
        var jwt = new SignedJWT(
                new JWSHeader.Builder(JWSAlgorithm.RS256)
                        .keyID(CORE_KEY.getKeyID())
                        .build(),
                claims);
        try {
            jwt.sign(new RSASSASigner(CORE_KEY));
        } catch (JOSEException e) {
            throw new IllegalStateException(e);
        }
        return jwt.serialize();
    }

    /** Core: publishes CORE_KEY and answers /api/** with "core". */
    static Server core() {
        var server = Server.start("core", 200);
        var jwks = new JWKSet(CORE_KEY.toPublicJWK()).toString();
        server.http.createContext("/.well-known/jwks.json", exchange -> respond(exchange, 200, jwks));
        return server;
    }

    /** An AI service instance: /health answers with the given status, /api/** with its name. */
    static Server aiService(String name, int healthStatus) {
        return Server.start(name, healthStatus);
    }

    static final class Server {
        final String name;
        final HttpServer http;
        final AtomicInteger hits = new AtomicInteger();

        private Server(String name, HttpServer http) {
            this.name = name;
            this.http = http;
        }

        static Server start(String name, int healthStatus) {
            try {
                var http = HttpServer.create(new InetSocketAddress("0.0.0.0", 0), 0);
                var server = new Server(name, http);
                http.createContext("/health", exchange -> respond(exchange, healthStatus, "{}"));
                http.createContext("/api/", exchange -> {
                    server.hits.incrementAndGet();
                    var user = exchange.getRequestHeaders().getFirst("X-User-Id");
                    var tenant = exchange.getRequestHeaders().getFirst("X-Tenant-Id");
                    var auth = exchange.getRequestHeaders().getFirst("Authorization") != null;
                    respond(exchange, 200, name + ";user=" + user + ";tenant=" + tenant + ";token=" + auth);
                });
                http.start();
                return server;
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
        }

        int port() {
            return http.getAddress().getPort();
        }

        String url() {
            return "http://localhost:" + port();
        }

        void stop() {
            http.stop(0);
        }
    }

    private static void respond(HttpExchange exchange, int status, String body) throws IOException {
        exchange.getRequestBody().readAllBytes();
        var bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(status, bytes.length);
        try (var out = exchange.getResponseBody()) {
            out.write(bytes);
        }
    }

    private static RSAKey generateKey() {
        try {
            return new RSAKeyGenerator(2048).keyIDFromThumbprint(true).generate();
        } catch (JOSEException e) {
            throw new IllegalStateException(e);
        }
    }
}
