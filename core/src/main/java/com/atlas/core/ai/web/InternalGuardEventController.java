package com.atlas.core.ai.web;

import com.atlas.core.ai.application.GuardEventService;
import com.atlas.core.ai.application.GuardEventService.NewGuardEvent;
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

/**
 * Where the AI service records what its guardrails stopped. A withheld excerpt belongs to no
 * member's request, so the service token is the credential and the event is written in a system
 * session for the workspace (row-level security still confines it there).
 */
@RestController
class InternalGuardEventController {

    private final GuardEventService events;
    private final ServiceTokenCheck serviceToken;

    InternalGuardEventController(GuardEventService events, ServiceTokenCheck serviceToken) {
        this.events = events;
        this.serviceToken = serviceToken;
    }

    @PostMapping("/internal/tenants/{tenantId}/guard-events")
    ResponseEntity<Void> record(
            @PathVariable UUID tenantId,
            @RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token,
            @RequestBody NewGuardEvent event) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        try {
            Sessions.callAs(Session.system(tenantId), () -> {
                events.record(event);
                return null;
            });
        } catch (IllegalArgumentException e) {
            return ResponseEntity.badRequest().build();
        }
        return ResponseEntity.status(HttpStatus.CREATED).build();
    }
}
