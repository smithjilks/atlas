package com.atlas.core.ai.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/**
 * Something the AI service's guardrails stopped: a question blocked as an injection, an excerpt or
 * web result withheld from the model, or an answer that recited the model's instructions.
 */
@Entity
@Table(name = "guard_events")
public class GuardEvent {

    public static final int MAX_SAMPLE_LENGTH = 300;
    public static final int MAX_REASON_LENGTH = 300;

    @Id
    private UUID id;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @Column(name = "user_id")
    private UUID userId;

    private String stage;

    private String action;

    private String layer;

    private String reason;

    private String sample;

    @Column(name = "created_at")
    private Instant createdAt;

    protected GuardEvent() {}

    public static GuardEvent record(
            UUID tenantId,
            UUID userId,
            String stage,
            String action,
            String layer,
            String reason,
            String sample,
            Instant now) {
        var event = new GuardEvent();
        event.id = Ids.newId();
        event.tenantId = tenantId;
        event.userId = userId;
        event.stage = stage;
        event.action = action;
        event.layer = layer;
        event.reason = cut(reason, MAX_REASON_LENGTH);
        event.sample = cut(sample == null ? "" : sample, MAX_SAMPLE_LENGTH);
        event.createdAt = now;
        return event;
    }

    private static String cut(String text, int length) {
        return text.length() <= length ? text : text.substring(0, length - 1) + "…";
    }

    public UUID id() {
        return id;
    }

    public UUID userId() {
        return userId;
    }

    public String stage() {
        return stage;
    }

    public String action() {
        return action;
    }

    public String layer() {
        return layer;
    }

    public String reason() {
        return reason;
    }

    public String sample() {
        return sample;
    }

    public Instant createdAt() {
        return createdAt;
    }
}
