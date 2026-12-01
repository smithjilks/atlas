package com.atlas.core.auth.application;

import com.atlas.core.auth.domain.RefreshToken;
import com.atlas.core.auth.domain.SignInSession;
import com.atlas.core.auth.domain.SignInSessionRepository;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.time.Duration;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionOperations;

/**
 * Sign-in sessions and their rotating refresh tokens. Starting and moving a session run as the
 * signed-in user; refreshing and ending start from just the token, find whose it is, then run as
 * that user so row-level security applies.
 */
@Service
public class SignInSessions {

    private static final Logger log = LoggerFactory.getLogger(SignInSessions.class);

    private final SignInSessionRepository repository;
    private final RefreshSettings settings;
    private final TransactionOperations transactions;
    private final Clock clock;

    SignInSessions(SignInSessionRepository repository, RefreshSettings settings, TransactionOperations transactions) {
        this.repository = repository;
        this.settings = settings;
        this.transactions = transactions;
        this.clock = Clock.systemUTC();
    }

    /** Starts a session for the current user, in a tenant or none yet, with its first refresh token. */
    public RefreshGrant start(UUID tenantId) {
        var userId = Sessions.require().userId();
        return transactions.execute(status -> {
            var now = clock.instant();
            var session = SignInSession.start(userId, tenantId, now, settings.sessionMaxAge());
            repository.add(session);
            return issue(session);
        });
    }

    /** Remembers the tenant the current user moved to, so tokens refreshed later stay in it. */
    public void moveTo(UUID sessionId, UUID tenantId) {
        transactions.executeWithoutResult(status -> repository.find(sessionId).ifPresent(s -> s.moveTo(tenantId)));
    }

    /**
     * Uses a refresh token: returns the next one and the session's tenant. A token used twice
     * (outside the grace period) revokes its session, and that is committed before failing.
     *
     * @throws InvalidRefreshTokenException if the token can't be used
     */
    public Refreshed refresh(String refreshToken) {
        var owner = repository.ownerOf(OpaqueTokens.hash(refreshToken)).orElseThrow(InvalidRefreshTokenException::new);
        var result = Sessions.callAs(
                Session.ofUser(owner.userId()), () -> transactions.execute(status -> rotate(owner.tokenId())));
        return Optional.ofNullable(result).orElseThrow(InvalidRefreshTokenException::new);
    }

    /** Ends the session a refresh token belongs to. Unknown tokens are ignored: signing out always succeeds. */
    public void end(String refreshToken) {
        repository
                .ownerOf(OpaqueTokens.hash(refreshToken))
                .ifPresent(owner -> Sessions.callAs(
                        Session.ofUser(owner.userId()),
                        () -> transactions.execute(status -> {
                            repository
                                    .lockToken(owner.tokenId())
                                    .flatMap(token -> repository.find(token.sessionId()))
                                    .ifPresent(session -> session.revoke(clock.instant()));
                            return null;
                        })));
    }

    /** Deletes sessions that ended more than a day ago, for every user. */
    public int purgeEnded() {
        return transactions.execute(
                status -> repository.purgeEndedBefore(clock.instant().minus(Duration.ofDays(1))));
    }

    /** @return the refreshed session, or {@code null} if the token was rejected */
    private Refreshed rotate(UUID tokenId) {
        var token = repository.lockToken(tokenId).orElse(null);
        var session = token == null ? null : repository.find(token.sessionId()).orElse(null);
        if (session == null) {
            return null;
        }
        var now = clock.instant();
        return switch (token.use(session, now, settings.reuseGrace())) {
            case ACCEPTED -> new Refreshed(session.userId(), session.tenantId(), issue(session));
            case REJECTED -> null;
            case REUSED -> {
                log.warn("Refresh token reused; ending sign-in session {} of user {}", session.id(), session.userId());
                session.revoke(now);
                yield null;
            }
        };
    }

    private RefreshGrant issue(SignInSession session) {
        var value = OpaqueTokens.generate();
        var token = RefreshToken.issue(session, OpaqueTokens.hash(value), clock.instant(), settings.idleTimeout());
        repository.add(token);
        return new RefreshGrant(session.id(), value, token.expiresAt());
    }

    /**
     * @param tenantId the tenant the session was working in, or {@code null}
     * @param grant the next refresh token
     */
    public record Refreshed(UUID userId, UUID tenantId, RefreshGrant grant) {}
}
