package com.atlas.core.ai.web;

import com.atlas.core.ai.application.AiSettingsService;
import com.atlas.core.ai.application.ModelAccess;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/**
 * Hands the AI service the workspace's model and decrypted key, for the member whose token it
 * forwards. Two things are required: that member's token (so the tenant and the ASK permission come
 * from it) and the service token, which only the AI service holds. The gateway routes /api/** only,
 * so this path is never reachable through it.
 */
@RestController
class InternalModelAccessController {

    static final String SERVICE_TOKEN_HEADER = "X-Atlas-Service-Token";
    private static final Logger log = LoggerFactory.getLogger(InternalModelAccessController.class);
    private static final String DEVELOPMENT_TOKEN = "dev-only-service-token-change-me";

    private final AiSettingsService settings;
    private final byte[] serviceToken;

    InternalModelAccessController(AiSettingsService settings, @Value("${atlas.internal.service-token}") String token) {
        this.settings = settings;
        this.serviceToken = token.getBytes(StandardCharsets.UTF_8);
        if (DEVELOPMENT_TOKEN.equals(token)) {
            log.warn(
                    "The AI service authenticates with the development token; set ATLAS_SERVICE_TOKEN outside development.");
        }
    }

    /** 404 when the workspace hasn't set up a model, 403 without the service token. */
    @GetMapping("/internal/model-access")
    ResponseEntity<ModelAccess> access(@RequestHeader(name = SERVICE_TOKEN_HEADER, required = false) String token) {
        if (token == null
                || serviceToken.length == 0
                || !MessageDigest.isEqual(serviceToken, token.getBytes(StandardCharsets.UTF_8))) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        return settings.access()
                .map(access ->
                        ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(access))
                .orElseGet(() -> ResponseEntity.notFound().build());
    }
}
