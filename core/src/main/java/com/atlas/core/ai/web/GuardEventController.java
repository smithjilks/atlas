package com.atlas.core.ai.web;

import com.atlas.core.ai.application.GuardEventService;
import com.atlas.core.ai.domain.GuardEvent;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** Admins read what the guardrails stopped in their workspace, newest first. */
@RestController
class GuardEventController {

    private final GuardEventService events;

    GuardEventController(GuardEventService events) {
        this.events = events;
    }

    @GetMapping("/api/guard-events")
    List<GuardEventResponse> recent() {
        return events.recent().stream().map(GuardEventResponse::of).toList();
    }

    record GuardEventResponse(
            UUID id,
            UUID userId,
            String stage,
            String action,
            String layer,
            String reason,
            String sample,
            Instant createdAt) {

        static GuardEventResponse of(GuardEvent e) {
            return new GuardEventResponse(
                    e.id(), e.userId(), e.stage(), e.action(), e.layer(), e.reason(), e.sample(), e.createdAt());
        }
    }
}
