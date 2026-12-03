package com.atlas.core.ai.web;

import com.atlas.core.ai.application.ModelUsageService;
import com.atlas.core.ai.application.ModelUsageService.NewUsage;
import com.atlas.core.shared.ServiceTokenCheck;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/** Where the AI service records each answer's model, tokens and cost, after the answer is sent. */
@RestController
class InternalUsageController {

    private final ModelUsageService usage;
    private final ServiceTokenCheck serviceToken;

    InternalUsageController(ModelUsageService usage, ServiceTokenCheck serviceToken) {
        this.usage = usage;
        this.serviceToken = serviceToken;
    }

    @PostMapping("/internal/tenants/{tenantId}/usage")
    ResponseEntity<Void> record(
            @PathVariable UUID tenantId,
            @RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token,
            @RequestBody NewUsage entry) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        try {
            Sessions.callAs(Session.system(tenantId), () -> {
                usage.record(entry);
                return null;
            });
        } catch (IllegalArgumentException e) {
            return ResponseEntity.badRequest().build();
        }
        return ResponseEntity.status(HttpStatus.CREATED).build();
    }
}
