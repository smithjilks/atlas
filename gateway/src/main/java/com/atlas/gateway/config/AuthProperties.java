package com.atlas.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * How the gateway verifies tokens.
 *
 * @param issuer the iss claim core puts in its tokens
 * @param jwkSetUri where core publishes its public keys; the host is a service id resolved through
 *     service discovery (lb), like the routes
 */
@ConfigurationProperties("atlas.auth")
public record AuthProperties(String issuer, String jwkSetUri) {

    public AuthProperties {
        issuer = issuer == null || issuer.isBlank() ? "atlas" : issuer;
        jwkSetUri = jwkSetUri == null || jwkSetUri.isBlank() ? "http://core/.well-known/jwks.json" : jwkSetUri;
    }
}
