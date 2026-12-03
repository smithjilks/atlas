package com.atlas.core.ai.infrastructure;

import com.atlas.core.ai.domain.ModelUsage;
import com.atlas.core.ai.domain.ModelUsageRepository;
import jakarta.persistence.EntityManager;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import org.springframework.stereotype.Repository;

@Repository
class JpaModelUsageRepository implements ModelUsageRepository {

    private final EntityManager entityManager;

    JpaModelUsageRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public ModelUsage save(ModelUsage usage) {
        entityManager.persist(usage);
        return usage;
    }

    @Override
    public List<DayTotal> perDay(Instant since) {
        List<?> rows = entityManager
                .createNativeQuery("""
                        select (created_at at time zone 'UTC')::date as day, count(*),
                               count(*) filter (where route = 'cache'),
                               coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0),
                               sum(cost_usd)
                        from model_usage where created_at >= :since
                        group by day order by day""")
                .setParameter("since", since)
                .getResultList();
        return rows.stream()
                .map(r -> (Object[]) r)
                .map(r -> new DayTotal(day(r[0]), number(r[1]), number(r[2]), number(r[3]), number(r[4]), money(r[5])))
                .toList();
    }

    @Override
    public List<ModelTotal> perModel(Instant since) {
        List<?> rows = entityManager
                .createNativeQuery("""
                        select route, provider, model, count(*),
                               coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0), sum(cost_usd)
                        from model_usage where created_at >= :since
                        group by route, provider, model order by count(*) desc""")
                .setParameter("since", since)
                .getResultList();
        return rows.stream()
                .map(r -> (Object[]) r)
                .map(r -> new ModelTotal(
                        (String) r[0],
                        (String) r[1],
                        (String) r[2],
                        number(r[3]),
                        number(r[4]),
                        number(r[5]),
                        money(r[6])))
                .toList();
    }

    @Override
    public Latency latency(Instant since) {
        var row = (Object[]) entityManager
                .createNativeQuery("""
                        select percentile_disc(0.5) within group (order by latency_ms),
                               percentile_disc(0.95) within group (order by latency_ms)
                        from model_usage where created_at >= :since and route <> 'cache'""")
                .setParameter("since", since)
                .getSingleResult();
        return new Latency(integer(row[0]), integer(row[1]));
    }

    private static LocalDate day(Object value) {
        return value instanceof java.sql.Date date ? date.toLocalDate() : (LocalDate) value;
    }

    private static long number(Object value) {
        return value == null ? 0 : ((Number) value).longValue();
    }

    private static Integer integer(Object value) {
        return value == null ? null : ((Number) value).intValue();
    }

    private static BigDecimal money(Object value) {
        return value == null ? null : new BigDecimal(value.toString());
    }
}
