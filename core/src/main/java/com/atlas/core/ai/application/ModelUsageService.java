package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.ModelUsage;
import com.atlas.core.ai.domain.ModelUsageRepository;
import com.atlas.core.ai.domain.ModelUsageRepository.DayTotal;
import com.atlas.core.ai.domain.ModelUsageRepository.Latency;
import com.atlas.core.ai.domain.ModelUsageRepository.ModelTotal;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.Duration;
import java.util.List;
import java.util.UUID;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** What each workspace's answers cost: recorded by the AI service, summed up for admins. */
@Service
public class ModelUsageService {

    static final int MAX_DAYS = 90;

    private final ModelUsageRepository usage;
    private final Clock clock = Clock.systemUTC();

    ModelUsageService(ModelUsageRepository usage) {
        this.usage = usage;
    }

    /** Recorded by the AI service, in a system session for the workspace. */
    @Transactional
    public void record(NewUsage entry) {
        if (!Session.SYSTEM_USER.equals(Sessions.require().userId())) {
            throw new AccessDeniedException("Usage is recorded by the AI service only");
        }
        usage.save(ModelUsage.record(
                Sessions.requireTenant(),
                entry.userId(),
                entry.feature(),
                entry.route(),
                entry.provider(),
                entry.model(),
                entry.inputTokens(),
                entry.outputTokens(),
                entry.costUsd(),
                entry.latencyMs(),
                clock.instant()));
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional(readOnly = true)
    public Summary summary(int days) {
        Sessions.requireTenant();
        if (days < 1 || days > MAX_DAYS) {
            throw new IllegalArgumentException("Choose between 1 and %d days".formatted(MAX_DAYS));
        }
        var since = clock.instant().minus(Duration.ofDays(days));
        return new Summary(days, usage.perDay(since), usage.perModel(since), usage.latency(since));
    }

    public record NewUsage(
            UUID userId,
            String feature,
            String route,
            String provider,
            String model,
            int inputTokens,
            int outputTokens,
            BigDecimal costUsd,
            int latencyMs) {}

    public record Summary(int days, List<DayTotal> perDay, List<ModelTotal> perModel, Latency latency) {}
}
