package com.atlas.core.tenancy.application;

import com.atlas.core.shared.DatabaseSession;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import com.atlas.core.tenancy.domain.Tenant;
import com.atlas.core.tenancy.domain.TenantRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Creating tenants. Whoever creates a tenant becomes its first admin. */
@Service
public class TenantService {

    private final TenantRepository tenants;
    private final MembershipRepository memberships;
    private final DatabaseSession database;

    TenantService(TenantRepository tenants, MembershipRepository memberships, DatabaseSession database) {
        this.tenants = tenants;
        this.memberships = memberships;
        this.database = database;
    }

    @Transactional
    public TenantMembership create(String name) {
        var creator = Sessions.require().userId();
        var tenant = tenants.add(Tenant.named(name));
        // The new tenant isn't the session's tenant yet; row-level security only lets this
        // transaction add its first member once the transaction is scoped to it.
        database.enterTenant(tenant.id());
        memberships.add(Membership.of(tenant.id(), creator, Role.ADMIN));
        return new TenantMembership(tenant.id(), tenant.name(), Role.ADMIN);
    }
}
