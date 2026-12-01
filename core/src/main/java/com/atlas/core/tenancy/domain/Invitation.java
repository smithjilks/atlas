package com.atlas.core.tenancy.domain;

import com.atlas.core.shared.Ids;
import com.atlas.core.tenancy.Role;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Locale;
import java.util.UUID;

/**
 * An invitation for an email address to join a tenant with a role. The link token is never
 * stored, only its hash: the token is derived from the id and expiry with a server secret, so the
 * database alone can't produce a working link.
 */
@Entity
@Table(name = "invitations")
public class Invitation {

    @Id
    private UUID id;

    @Column(name = "tenant_id", updatable = false)
    private UUID tenantId;

    private String email;

    @Enumerated(EnumType.STRING)
    private Role role;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "token_hash")
    private String tokenHash;

    @Column(name = "invited_by", updatable = false)
    private UUID invitedBy;

    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @Column(name = "expires_at")
    private Instant expiresAt;

    @Column(name = "accepted_at")
    private Instant acceptedAt;

    protected Invitation() {}

    private Invitation(UUID tenantId, String email, Role role, UUID invitedBy, Instant now, Instant expiresAt) {
        this.id = Ids.newId();
        this.tenantId = tenantId;
        this.email = email;
        this.role = role;
        this.invitedBy = invitedBy;
        this.createdAt = now;
        this.expiresAt = expiresAt;
    }

    /**
     * A new pending invitation. Its id is assigned here rather than on insert, because the link
     * token is derived from it: call {@link #useTokenHash} before saving.
     */
    public static Invitation pending(
            UUID tenantId, String email, Role role, UUID invitedBy, Instant now, Instant expiresAt) {
        if (role == null) {
            throw new IllegalArgumentException("An invitation needs a role");
        }
        return new Invitation(tenantId, canonicalEmail(email), role, invitedBy, now, truncate(expiresAt));
    }

    public void useTokenHash(String tokenHash) {
        this.tokenHash = tokenHash;
    }

    /**
     * Extends the invitation; the caller issues a new token, which invalidates the old link. The
     * expiry always moves forward (by at least a second), because the token is derived from it: an
     * unchanged expiry would leave the old link working.
     */
    public void renew(Instant newExpiresAt) {
        requirePending();
        var renewed = truncate(newExpiresAt);
        this.expiresAt = renewed.isAfter(expiresAt) ? renewed : expiresAt.plusSeconds(1);
    }

    public void accept(Instant now) {
        requirePending();
        if (isExpired(now)) {
            throw new IllegalStateException("Invitation has expired");
        }
        this.acceptedAt = now;
    }

    public boolean isExpired(Instant now) {
        return !now.isBefore(expiresAt);
    }

    public boolean isAccepted() {
        return acceptedAt != null;
    }

    public UUID id() {
        return id;
    }

    public UUID tenantId() {
        return tenantId;
    }

    public String email() {
        return email;
    }

    public Role role() {
        return role;
    }

    public UUID invitedBy() {
        return invitedBy;
    }

    public Instant createdAt() {
        return createdAt;
    }

    public Instant expiresAt() {
        return expiresAt;
    }

    private void requirePending() {
        if (isAccepted()) {
            throw new IllegalStateException("Invitation was already accepted");
        }
    }

    /** Lower-case and trimmed, matching how accounts store email addresses. */
    public static String canonicalEmail(String email) {
        var canonical = email == null ? "" : email.strip().toLowerCase(Locale.ROOT);
        if (!canonical.matches("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$") || canonical.length() > 254) {
            throw new IllegalArgumentException("Not a valid email address");
        }
        return canonical;
    }

    /** Whole seconds, so the expiry the token is derived from survives a database round trip exactly. */
    private static Instant truncate(Instant instant) {
        return instant.truncatedTo(ChronoUnit.SECONDS);
    }
}
