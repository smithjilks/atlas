package com.atlas.core.shared;

import java.util.UUID;

/**
 * Publishes integration events for other services through the transactional outbox. The event is
 * written in the caller's transaction, so it goes out only if the change it describes is
 * committed, and is delivered at least once: consumers must tolerate duplicates.
 */
public interface Outbox {

    /**
     * Records an event for publishing. Requires an active transaction scoped to the tenant.
     *
     * @param aggregateType what kind of thing changed; picks the Kafka topic
     * @param aggregateId which one; the Kafka key, so one aggregate's events stay in order
     * @param eventType what happened, sent as the eventType header
     * @param payload the event body, serialised as JSON
     */
    void publish(UUID tenantId, String aggregateType, String aggregateId, String eventType, Object payload);
}
