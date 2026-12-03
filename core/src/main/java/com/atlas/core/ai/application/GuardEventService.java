package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.GuardEvent;
import com.atlas.core.ai.domain.GuardEventRepository;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** The audit log of what the AI service's guardrails stopped, per workspace. */
@Service
public class GuardEventService {

    static final int RECENT_LIMIT = 100;
    static final Set<String> STAGES = Set.of("question", "excerpt", "web", "answer");
    static final Set<String> ACTIONS = Set.of("blocked", "withheld");
    static final Set<String> LAYERS = Set.of("rules", "classifier", "policy");

    private final GuardEventRepository events;
    private final Clock clock = Clock.systemUTC();

    GuardEventService(GuardEventRepository events) {
        this.events = events;
    }

    /** Recorded by the AI service, in a system session for the workspace. */
    @Transactional
    public void record(NewGuardEvent event) {
        if (!Session.SYSTEM_USER.equals(Sessions.require().userId())) {
            throw new AccessDeniedException("Guard events are recorded by the AI service only");
        }
        if (!STAGES.contains(event.stage())
                || !ACTIONS.contains(event.action())
                || !LAYERS.contains(event.layer())
                || event.reason() == null
                || event.reason().isBlank()) {
            throw new IllegalArgumentException("Not a guard event");
        }
        events.save(GuardEvent.record(
                Sessions.requireTenant(),
                event.userId(),
                event.stage(),
                event.action(),
                event.layer(),
                event.reason(),
                event.sample(),
                clock.instant()));
    }

    @Transactional(readOnly = true)
    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    public List<GuardEvent> recent() {
        Sessions.requireTenant();
        return events.recent(RECENT_LIMIT);
    }

    public record NewGuardEvent(UUID userId, String stage, String action, String layer, String reason, String sample) {}
}
