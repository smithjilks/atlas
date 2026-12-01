package com.atlas.core.auth.infrastructure;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Token settings.
 *
 * @param issuer the iss claim; the gateway checks it
 * @param tokenTtl how long an access token stays valid; short, because revocation relies on it
 *     (core also re-checks membership on every request)
 * @param privateKey location of the PKCS#8 PEM signing key; with publicKey unset, a key pair is
 *     generated at startup (development only: tokens stop working when core restarts)
 * @param publicKey location of the matching X.509 PEM public key
 * @param refreshIdleTimeout a refresh token lapses if unused this long
 * @param sessionMaxAge a sign-in ends this long after it started, however often it is refreshed
 * @param refreshReuseGrace how long a used refresh token is still accepted, for a browser's
 *     concurrent requests; reuse after that ends the sign-in
 */
@ConfigurationProperties("atlas.auth")
record AuthProperties(
        String issuer,
        Duration tokenTtl,
        String privateKey,
        String publicKey,
        Duration refreshIdleTimeout,
        Duration sessionMaxAge,
        Duration refreshReuseGrace) {

    AuthProperties {
        issuer = issuer == null || issuer.isBlank() ? "atlas" : issuer;
        tokenTtl = tokenTtl == null ? Duration.ofMinutes(15) : tokenTtl;
        refreshIdleTimeout = refreshIdleTimeout == null ? Duration.ofDays(7) : refreshIdleTimeout;
        sessionMaxAge = sessionMaxAge == null ? Duration.ofDays(30) : sessionMaxAge;
        refreshReuseGrace = refreshReuseGrace == null ? Duration.ofSeconds(30) : refreshReuseGrace;
    }

    boolean hasConfiguredKeys() {
        return privateKey != null && !privateKey.isBlank() && publicKey != null && !publicKey.isBlank();
    }
}
