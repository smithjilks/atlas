package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import jakarta.persistence.EntityManager;
import jakarta.persistence.LockModeType;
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
    public List<Membership> findAllInTenant(UUID tenantId) {
        return entityManager
                .createQuery(
                        "from Membership m where m.key.tenantId = :tenantId order by m.createdAt, m.key.userId",
                        Membership.class)
                .setParameter("tenantId", tenantId)
                .getResultList();
    }

    @Override
    public List<Membership> lockAdmins(UUID tenantId) {
        return entityManager
                .createQuery(
                        "from Membership m where m.key.tenantId = :tenantId and m.role = :role order by m.key.userId",
                        Membership.class)
                .setParameter("tenantId", tenantId)
                .setParameter("role", Role.ADMIN)
                .setLockMode(LockModeType.PESSIMISTIC_WRITE)
                .getResultList();
    }

    @Override
    public void remove(Membership membership) {
        entityManager.remove(membership);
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
