package com.atlas.core.ai.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Set;
import java.util.UUID;

/** One answer the AI service gave: which model (or the cache) answered, and what it cost. */
@Entity
@Table(name = "model_usage")
public class ModelUsage {

    public static final Set<String> FEATURES = Set.of("ask", "assistant");
    public static final Set<String> ROUTES = Set.of("main", "fast", "fallback", "cache");

    @Id
    private UUID id;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @Column(name = "user_id")
    private UUID userId;

    private String feature;

    private String route;

    private String provider;

    private String model;

    @Column(name = "input_tokens")
    private int inputTokens;

    @Column(name = "output_tokens")
    private int outputTokens;

    @Column(name = "cost_usd")
    private BigDecimal costUsd;

    @Column(name = "latency_ms")
    private int latencyMs;

    @Column(name = "created_at")
    private Instant createdAt;

    protected ModelUsage() {}

    public static ModelUsage record(
            UUID tenantId,
            UUID userId,
            String feature,
            String route,
            String provider,
            String model,
            int inputTokens,
            int outputTokens,
            BigDecimal costUsd,
            int latencyMs,
            Instant now) {
        if (!FEATURES.contains(feature) || !ROUTES.contains(route)) {
            throw new IllegalArgumentException("Not a usage record");
        }
        if (inputTokens < 0 || outputTokens < 0 || latencyMs < 0 || (costUsd != null && costUsd.signum() < 0)) {
            throw new IllegalArgumentException("Usage can't be negative");
        }
        var usage = new ModelUsage();
        usage.id = Ids.newId();
        usage.tenantId = tenantId;
        usage.userId = userId;
        usage.feature = feature;
        usage.route = route;
        usage.provider = provider;
        usage.model = model;
        usage.inputTokens = inputTokens;
        usage.outputTokens = outputTokens;
        usage.costUsd = costUsd;
        usage.latencyMs = latencyMs;
        usage.createdAt = now;
        return usage;
    }
}
