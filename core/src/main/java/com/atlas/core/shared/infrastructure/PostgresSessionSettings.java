package com.atlas.core.shared.infrastructure;

import jakarta.persistence.EntityManager;
import java.util.UUID;
import org.hibernate.Session;

/**
 * Writes the transaction-local settings that the row-level security policies read
 * (app.user_id, app.tenant_id). {@code set_config(..., true)} lasts until the transaction ends, so
 * a pooled connection never carries one request's identity into the next.
 */
final class PostgresSessionSettings {

    private static final String SET_BOTH =
            "select set_config('app.user_id', ?, true), set_config('app.tenant_id', ?, true)";
    private static final String SET_TENANT = "select set_config('app.tenant_id', ?, true)";

    private PostgresSessionSettings() {}

    static void apply(EntityManager entityManager, UUID userId, UUID tenantId) {
        entityManager.unwrap(Session.class).doWork(connection -> {
            try (var statement = connection.prepareStatement(SET_BOTH)) {
                statement.setString(1, text(userId));
                statement.setString(2, text(tenantId));
                statement.execute();
            }
        });
    }

    static void applyTenant(EntityManager entityManager, UUID tenantId) {
        entityManager.unwrap(Session.class).doWork(connection -> {
            try (var statement = connection.prepareStatement(SET_TENANT)) {
                statement.setString(1, text(tenantId));
                statement.execute();
            }
        });
    }

    private static String text(UUID id) {
        return id == null ? "" : id.toString();
    }
}
