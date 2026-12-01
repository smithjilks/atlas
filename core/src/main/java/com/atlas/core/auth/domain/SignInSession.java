package com.atlas.core.auth.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Duration;
import java.time.Instant;
import java.util.UUID;

/**
 * One sign-in on one device. Refresh tokens keep it going, but only until its fixed end: after
 * that the user signs in again however active they have been. Revoking it (sign-out, or a reused
 * refresh token) stops every refresh token it issued.
 */
@Entity
@Table(name = "sign_in_sessions")
public class SignInSession {

    @Id
    private UUID id;

    @Column(name = "user_id", updatable = false)
    private UUID userId;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @Column(name = "expires_at", updatable = false)
    private Instant expiresAt;

    @Column(name = "revoked_at")
    private Instant revokedAt;

    protected SignInSession() {}

    private SignInSession(UUID userId, UUID tenantId, Instant now, Instant expiresAt) {
        this.id = Ids.newId();
        this.userId = userId;
        this.tenantId = tenantId;
        this.createdAt = now;
        this.expiresAt = expiresAt;
    }

    /**
     * @param tenantId the tenant the user starts in, or {@code null} if they belong to none yet
     * @param maxAge how long the session can last, however often it is refreshed
     */
    public static SignInSession start(UUID userId, UUID tenantId, Instant now, Duration maxAge) {
        if (userId == null) {
            throw new IllegalArgumentException("A session needs a user");
        }
        if (maxAge == null || maxAge.isNegative() || maxAge.isZero()) {
            throw new IllegalArgumentException("A session needs a positive maximum age");
        }
        return new SignInSession(userId, tenantId, now, now.plus(maxAge));
    }

    /** Remembers the tenant the user switched to, so refreshed tokens stay in it. */
    public void moveTo(UUID tenantId) {
        this.tenantId = tenantId;
    }

    /** Ends the session. Revoking again keeps the first time. */
    public void revoke(Instant now) {
        if (revokedAt == null) {
            revokedAt = now;
        }
    }

    public boolean isActive(Instant now) {
        return revokedAt == null && now.isBefore(expiresAt);
    }

    public UUID id() {
        return id;
    }

    public UUID userId() {
        return userId;
    }

    public UUID tenantId() {
        return tenantId;
    }

    public Instant expiresAt() {
        return expiresAt;
    }
}
