package com.atlas.core.tenancy.domain;

import com.atlas.core.tenancy.TenantMembership;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for memberships. Row-level security limits it to the session's tenant and own memberships. */
public interface MembershipRepository {

    void add(Membership membership);

    Optional<Membership> find(UUID tenantId, UUID userId);

    /** Everyone in the tenant, longest-standing first. */
    List<Membership> findAllInTenant(UUID tenantId);

    /**
     * The tenant's admins, locked until the transaction ends. Changes that could remove an admin
     * take this lock first, so two of them can't each see "another admin remains" and both proceed.
     */
    List<Membership> lockAdmins(UUID tenantId);

    void remove(Membership membership);

    /** The user's memberships with tenant names, alphabetically. */
    List<TenantMembership> findAllForUser(UUID userId);
}
