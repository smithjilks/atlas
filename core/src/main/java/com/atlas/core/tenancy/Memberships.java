package com.atlas.core.tenancy;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * Public API of the tenancy module for other modules. Callers must run as the user in question
 * (see {@link com.atlas.core.shared.Sessions}); row-level security limits what they see.
 */
public interface Memberships {

    /** Every tenant the user belongs to, by name. */
    List<TenantMembership> forUser(UUID userId);

    /** The user's role in the tenant, or empty if they are not (or no longer) a member. */
    Optional<Role> roleIn(UUID tenantId, UUID userId);
}
