package com.atlas.core.ai.web;

import com.atlas.core.ai.application.AiSettingsService;
import com.atlas.core.ai.application.AnswerInstructionsService;
import com.atlas.core.ai.application.ModelAccess;
import com.atlas.core.shared.ServiceTokenCheck;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/**
 * Hands the AI service the workspace's model, decrypted key and active answer instructions, for
 * the member whose token it forwards. Two things are required: that member's token (so the tenant and the ASK permission come
 * from it) and the service token, which only the AI service holds.
 */
@RestController
class InternalModelAccessController {

    private final AiSettingsService settings;
    private final AnswerInstructionsService instructions;
    private final ServiceTokenCheck serviceToken;

    InternalModelAccessController(
            AiSettingsService settings, AnswerInstructionsService instructions, ServiceTokenCheck serviceToken) {
        this.settings = settings;
        this.instructions = instructions;
        this.serviceToken = serviceToken;
    }

    /** 404 when the workspace hasn't set up a model, 403 without the service token. */
    @GetMapping("/internal/model-access")
    ResponseEntity<ModelAccess> access(@RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        return settings.access()
                .map(access -> access.withInstructions(instructions.active().orElse(null)))
                .map(access ->
                        ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(access))
                .orElseGet(() -> ResponseEntity.notFound().build());
    }
}
