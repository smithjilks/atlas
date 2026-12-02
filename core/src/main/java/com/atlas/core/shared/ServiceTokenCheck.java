package com.atlas.core.shared;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * The shared secret the AI service sends on /internal/** calls, next to the member's own token.
 * The gateway routes /api/** only, so internal paths are never reachable through it; the token
 * keeps anything else on the network from calling them with a stolen member token.
 */
@Component
public class ServiceTokenCheck {

    public static final String HEADER = "X-Atlas-Service-Token";
    private static final Logger log = LoggerFactory.getLogger(ServiceTokenCheck.class);
    private static final String DEVELOPMENT_TOKEN = "dev-only-service-token-change-me";

    private final byte[] serviceToken;

    ServiceTokenCheck(@Value("${atlas.internal.service-token}") String token) {
        this.serviceToken = token.getBytes(StandardCharsets.UTF_8);
        if (DEVELOPMENT_TOKEN.equals(token)) {
            log.warn(
                    "The AI service authenticates with the development token; set ATLAS_SERVICE_TOKEN outside development.");
        }
    }

    /** Compared in constant time. */
    public boolean accepts(String token) {
        return token != null
                && serviceToken.length > 0
                && MessageDigest.isEqual(serviceToken, token.getBytes(StandardCharsets.UTF_8));
    }
}
