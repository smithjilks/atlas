package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.domain.Invitation;
import com.atlas.core.tenancy.domain.InvitationRepository;
import jakarta.persistence.EntityManager;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class JpaInvitationRepository implements InvitationRepository {

    private final EntityManager entityManager;
    private final JdbcClient jdbc;

    JpaInvitationRepository(EntityManager entityManager, JdbcClient jdbc) {
        this.entityManager = entityManager;
        this.jdbc = jdbc;
    }

    @Override
    public Invitation add(Invitation invitation) {
        entityManager.persist(invitation);
        return invitation;
    }

    @Override
    public Optional<Invitation> findById(UUID id) {
        return Optional.ofNullable(entityManager.find(Invitation.class, id));
    }

    @Override
    public List<Invitation> findPendingInTenant(UUID tenantId) {
        return entityManager
                .createQuery(
                        "from Invitation i where i.tenantId = :tenantId and i.acceptedAt is null order by i.createdAt desc",
                        Invitation.class)
                .setParameter("tenantId", tenantId)
                .getResultList();
    }

    @Override
    public Optional<Invitation> findPending(UUID tenantId, String email) {
        return entityManager
                .createQuery(
                        "from Invitation i where i.tenantId = :tenantId and i.email = :email and i.acceptedAt is null",
                        Invitation.class)
                .setParameter("tenantId", tenantId)
                .setParameter("email", email)
                .getResultStream()
                .findFirst();
    }

    @Override
    public void delete(Invitation invitation) {
        entityManager.remove(invitation);
    }

    @Override
    public Optional<InvitationLookup> lookup(String tokenHash) {
        return jdbc.sql(
                        "select id, tenant_id, tenant_name, email, role, expires_at, accepted_at from invitation_by_token_hash(?)")
                .param(tokenHash)
                .query((rs, row) -> new InvitationLookup(
                        rs.getObject("id", UUID.class),
                        rs.getObject("tenant_id", UUID.class),
                        rs.getString("tenant_name"),
                        rs.getString("email"),
                        Role.valueOf(rs.getString("role")),
                        rs.getObject("expires_at", OffsetDateTime.class).toInstant(),
                        Optional.ofNullable(rs.getObject("accepted_at", OffsetDateTime.class))
                                .map(OffsetDateTime::toInstant)
                                .orElse(null)))
                .optional();
    }
}
