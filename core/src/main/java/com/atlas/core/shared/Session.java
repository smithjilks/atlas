package com.atlas.core.shared;

import java.util.Optional;
import java.util.UUID;

/**
 * Who a unit of work runs for: the signed-in user and, once they have picked one, the tenant
 * their token is scoped to. Database transactions copy it into the settings that row-level
 * security reads, so queries only see that user's and tenant's rows.
 *
 * @param userId the signed-in user
 * @param tenantId the current tenant, or {@code null} for a token not scoped to a tenant
 */
public record Session(UUID userId, UUID tenantId) {

    public Session {
        if (userId == null) {
            throw new IllegalArgumentException("A session needs a user");
        }
    }

    public static Session ofUser(UUID userId) {
        return new Session(userId, null);
    }

    public static Session of(UUID userId, UUID tenantId) {
        return new Session(userId, tenantId);
    }

    public Optional<UUID> tenant() {
        return Optional.ofNullable(tenantId);
    }
}
