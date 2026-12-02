package com.atlas.core.shared;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * The shared secret the ingestion worker sends on /internal/tenants/** calls. Unlike the AI
 * service, the worker acts for no member, so this token alone opens any tenant's settings: it is a
 * separate secret, held only by the worker, and the gateway never routes internal paths.
 */
@Component
public class WorkerTokenCheck {

    public static final String HEADER = "X-Atlas-Worker-Token";
    private static final Logger log = LoggerFactory.getLogger(WorkerTokenCheck.class);
    private static final String DEVELOPMENT_TOKEN = "dev-only-worker-token-change-me";

    private final SharedSecret workerToken;

    WorkerTokenCheck(@Value("${atlas.internal.worker-token}") String token) {
        this.workerToken = new SharedSecret(token);
        if (DEVELOPMENT_TOKEN.equals(token)) {
            log.warn(
                    "The ingestion worker authenticates with the development token; set ATLAS_WORKER_TOKEN outside development.");
        }
    }

    /** Compared in constant time. */
    public boolean accepts(String token) {
        return workerToken.matches(token);
    }
}
