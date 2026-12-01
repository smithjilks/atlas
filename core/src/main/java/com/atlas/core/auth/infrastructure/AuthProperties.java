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
 */
@ConfigurationProperties("atlas.auth")
record AuthProperties(String issuer, Duration tokenTtl, String privateKey, String publicKey) {

    AuthProperties {
        issuer = issuer == null || issuer.isBlank() ? "atlas" : issuer;
        tokenTtl = tokenTtl == null ? Duration.ofMinutes(15) : tokenTtl;
    }

    boolean hasConfiguredKeys() {
        return privateKey != null && !privateKey.isBlank() && publicKey != null && !publicKey.isBlank();
    }
}
