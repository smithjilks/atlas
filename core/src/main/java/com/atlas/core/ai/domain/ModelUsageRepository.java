package com.atlas.core.ai.domain;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

/** The current workspace's usage (row-level security picks the workspace). */
public interface ModelUsageRepository {

    ModelUsage save(ModelUsage usage);

    /** Totals per day (UTC) since a time, oldest first. */
    List<DayTotal> perDay(Instant since);

    /** Totals per route and model since a time, most answers first. */
    List<ModelTotal> perModel(Instant since);

    /** Latency percentiles for answers from models (cache hits excluded) since a time. */
    Latency latency(Instant since);

    record DayTotal(
            LocalDate day, long answers, long cached, long inputTokens, long outputTokens, BigDecimal costUsd) {}

    record ModelTotal(
            String route,
            String provider,
            String model,
            long answers,
            long inputTokens,
            long outputTokens,
            BigDecimal costUsd) {}

    record Latency(Integer p50Ms, Integer p95Ms) {}
}
