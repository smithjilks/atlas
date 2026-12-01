package com.atlas.core.tenancy.domain;

import java.util.Optional;
import java.util.UUID;

/** Persistence port for tenants. Row-level security limits reads to tenants the session belongs to. */
public interface TenantRepository {

    /** Stores a new tenant and assigns its id. */
    Tenant add(Tenant tenant);

    Optional<Tenant> findById(UUID id);
}
