package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.tenancy.domain.Tenant;
import com.atlas.core.tenancy.domain.TenantRepository;
import jakarta.persistence.EntityManager;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

@Repository
class JpaTenantRepository implements TenantRepository {

    private final EntityManager entityManager;

    JpaTenantRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public Tenant add(Tenant tenant) {
        entityManager.persist(tenant);
        return tenant;
    }

    @Override
    public Optional<Tenant> findById(UUID id) {
        return Optional.ofNullable(entityManager.find(Tenant.class, id));
    }
}
