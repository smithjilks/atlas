package com.atlas.core.tenancy.domain;

import com.atlas.core.tenancy.Role;
import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import jakarta.persistence.EmbeddedId;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/** A user's membership of a tenant, with their role there. */
@Entity
@Table(name = "memberships")
public class Membership {

    @EmbeddedId
    private Key key;

    @Enumerated(EnumType.STRING)
    private Role role;

    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    protected Membership() {}

    private Membership(UUID tenantId, UUID userId, Role role) {
        this.key = new Key(tenantId, userId);
        this.role = role;
        this.createdAt = Instant.now();
    }

    public static Membership of(UUID tenantId, UUID userId, Role role) {
        return new Membership(tenantId, userId, role);
    }

    public UUID tenantId() {
        return key.tenantId;
    }

    public UUID userId() {
        return key.userId;
    }

    public Role role() {
        return role;
    }

    public Instant joinedAt() {
        return createdAt;
    }

    public boolean isAdmin() {
        return role == Role.ADMIN;
    }

    /** Changes the role. Callers check {@link AdminPolicy} first so the tenant keeps an admin. */
    public void changeRole(Role role) {
        if (role == null) {
            throw new IllegalArgumentException("A membership needs a role");
        }
        this.role = role;
    }

    @Embeddable
    public record Key(
            @Column(name = "tenant_id") UUID tenantId,
            @Column(name = "user_id") UUID userId) {}
}
