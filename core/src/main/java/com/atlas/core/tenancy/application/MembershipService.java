package com.atlas.core.tenancy.application;

import com.atlas.core.tenancy.Memberships;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class MembershipService implements Memberships {

    private final MembershipRepository memberships;

    MembershipService(MembershipRepository memberships) {
        this.memberships = memberships;
    }

    @Override
    @Transactional(readOnly = true)
    public List<TenantMembership> forUser(UUID userId) {
        return memberships.findAllForUser(userId);
    }

    @Override
    @Transactional(readOnly = true)
    public Optional<Role> roleIn(UUID tenantId, UUID userId) {
        return memberships.find(tenantId, userId).map(Membership::role);
    }
}
