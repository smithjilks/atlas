package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import jakarta.persistence.EntityManager;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

@Repository
class JpaMembershipRepository implements MembershipRepository {

    private final EntityManager entityManager;

    JpaMembershipRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public void add(Membership membership) {
        // persist, not merge: the key is assigned, and merge would look the row up first.
        entityManager.persist(membership);
    }

    @Override
    public Optional<Membership> find(UUID tenantId, UUID userId) {
        return Optional.ofNullable(entityManager.find(Membership.class, new Membership.Key(tenantId, userId)));
    }

    @Override
    public List<TenantMembership> findAllForUser(UUID userId) {
        return entityManager
                .createQuery("""
                        select new com.atlas.core.tenancy.TenantMembership(t.id, t.name, m.role)
                        from Membership m join Tenant t on t.id = m.key.tenantId
                        where m.key.userId = :userId
                        order by t.name, t.id
                        """, TenantMembership.class)
                .setParameter("userId", userId)
                .getResultList();
    }
}
