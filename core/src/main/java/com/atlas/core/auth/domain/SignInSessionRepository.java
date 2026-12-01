package com.atlas.core.auth.domain;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for sign-in sessions and refresh tokens. Row-level security limits it to the current user. */
public interface SignInSessionRepository {

    void add(SignInSession session);

    void add(RefreshToken token);

    Optional<SignInSession> find(UUID sessionId);

    /** The token, locked until the transaction ends, so concurrent refreshes take turns. */
    Optional<RefreshToken> lockToken(UUID tokenId);

    /**
     * Whose refresh token a hash belongs to, before anyone is signed in. The only read not limited
     * by the session, so it returns ids only.
     */
    Optional<TokenOwner> ownerOf(String tokenHash);

    /** Deletes, for every user, sessions that expired or were revoked before the time. */
    int purgeEndedBefore(Instant time);

    record TokenOwner(UUID tokenId, UUID userId) {}
}
