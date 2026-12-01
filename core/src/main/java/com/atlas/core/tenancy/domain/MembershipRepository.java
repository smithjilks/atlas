package com.atlas.core.tenancy.domain;

import com.atlas.core.tenancy.TenantMembership;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for memberships. Row-level security limits it to the session's tenant and own memberships. */
public interface MembershipRepository {

    void add(Membership membership);

    Optional<Membership> find(UUID tenantId, UUID userId);

    /** The user's memberships with tenant names, alphabetically. */
    List<TenantMembership> findAllForUser(UUID userId);
}
