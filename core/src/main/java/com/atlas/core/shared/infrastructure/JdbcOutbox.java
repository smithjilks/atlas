package com.atlas.core.shared.infrastructure;

import com.atlas.core.shared.Ids;
import com.atlas.core.shared.Outbox;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

/**
 * Writes outbox events to the outbox_events table, which Debezium streams to Kafka, and purges
 * old ones. JdbcClient runs on the transaction's connection, so the insert commits or rolls back
 * with the caller's changes.
 */
@Component
class JdbcOutbox implements Outbox {

    private static final Logger log = LoggerFactory.getLogger(JdbcOutbox.class);

    private final JdbcClient jdbc;
    private final JsonMapper json;
    private final Duration retention;
    private final Clock clock = Clock.systemUTC();

    JdbcOutbox(JdbcClient jdbc, JsonMapper json, @Value("${atlas.outbox.retention:7d}") Duration retention) {
        this.jdbc = jdbc;
        this.json = json;
        this.retention = retention;
    }

    @Override
    @Transactional(propagation = Propagation.MANDATORY)
    public void publish(UUID tenantId, String aggregateType, String aggregateId, String eventType, Object payload) {
        jdbc.sql("""
                        insert into outbox_events (id, tenant_id, aggregate_type, aggregate_id, event_type, payload, created_at)
                        values (?, ?, ?, ?, ?, cast(? as jsonb), ?)
                        """)
                .params(
                        Ids.newId(),
                        tenantId,
                        aggregateType,
                        aggregateId,
                        eventType,
                        json.writeValueAsString(payload),
                        Timestamp.from(clock.instant()))
                .update();
    }

    /** Deletes events older than the retention period; they were published long ago. */
    @Scheduled(cron = "${atlas.outbox.purge-cron:0 45 3 * * *}")
    void purge() {
        var deleted = jdbc.sql("select purge_outbox_events(?)")
                .param(Timestamp.from(clock.instant().minus(retention)))
                .query(Integer.class)
                .single();
        if (deleted > 0) {
            log.info("Deleted {} published outbox events", deleted);
        }
    }
}
