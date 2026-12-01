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
 * A single-use credential that gets a new access token (and the next refresh token) for a
 * session. Only its hash is stored.
 *
 * <p>Using one twice means it was copied: the session is revoked so neither copy works. The one
 * exception is a short grace period, because a browser may send several requests at once that
 * all refresh with the same token.
 */
@Entity
@Table(name = "refresh_tokens")
public class RefreshToken {

    /** What presenting a refresh token leads to. */
    public enum Use {
        /** Accepted: issue the next token. */
        ACCEPTED,
        /** Expired, or its session has ended. */
        REJECTED,
        /** Already used, outside the grace period: the token was copied. */
        REUSED
    }

    @Id
    private UUID id;

    @Column(name = "session_id", updatable = false)
    private UUID sessionId;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, read by the row-level security policy, not in Java
    @Column(name = "user_id", updatable = false)
    private UUID userId;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "token_hash", updatable = false)
    private String tokenHash;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @Column(name = "expires_at", updatable = false)
    private Instant expiresAt;

    @Column(name = "used_at")
    private Instant usedAt;

    protected RefreshToken() {}

    private RefreshToken(SignInSession session, String tokenHash, Instant now, Instant expiresAt) {
        this.id = Ids.newId();
        this.sessionId = session.id();
        this.userId = session.userId();
        this.tokenHash = tokenHash;
        this.createdAt = now;
        this.expiresAt = expiresAt;
    }

    /**
     * A new token for the session. It lapses after {@code idleTimeout} unless used, and never
     * outlives its session.
     */
    public static RefreshToken issue(SignInSession session, String tokenHash, Instant now, Duration idleTimeout) {
        if (tokenHash == null || tokenHash.isBlank()) {
            throw new IllegalArgumentException("A refresh token needs a hash");
        }
        var lapses = now.plus(idleTimeout);
        return new RefreshToken(
                session, tokenHash, now, lapses.isBefore(session.expiresAt()) ? lapses : session.expiresAt());
    }

    /** Presents this token to refresh its session, marking it used if this is the first time. */
    public Use use(SignInSession session, Instant now, Duration reuseGrace) {
        if (!session.id().equals(sessionId)) {
            throw new IllegalArgumentException("Not this token's session");
        }
        if (!session.isActive(now) || !now.isBefore(expiresAt)) {
            return Use.REJECTED;
        }
        if (usedAt == null) {
            usedAt = now;
            return Use.ACCEPTED;
        }
        return now.isBefore(usedAt.plus(reuseGrace)) ? Use.ACCEPTED : Use.REUSED;
    }

    public UUID id() {
        return id;
    }

    public UUID sessionId() {
        return sessionId;
    }

    public Instant expiresAt() {
        return expiresAt;
    }
}
