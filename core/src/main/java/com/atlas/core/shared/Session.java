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

    /**
     * The user id of background work done for a tenant with no person behind it, such as applying
     * another service's event. It matches no account, so user-scoped rows stay hidden.
     */
    public static final UUID SYSTEM_USER = new UUID(0, 0);

    public Session {
        if (userId == null) {
            throw new IllegalArgumentException("A session needs a user");
        }
    }

    public static Session ofUser(UUID userId) {
        return new Session(userId, null);
    }

    /** Background work scoped to one tenant; see {@link #SYSTEM_USER}. */
    public static Session system(UUID tenantId) {
        if (tenantId == null) {
            throw new IllegalArgumentException("A system session needs a tenant");
        }
        return new Session(SYSTEM_USER, tenantId);
    }

    public static Session of(UUID userId, UUID tenantId) {
        return new Session(userId, tenantId);
    }

    public Optional<UUID> tenant() {
        return Optional.ofNullable(tenantId);
    }
}
