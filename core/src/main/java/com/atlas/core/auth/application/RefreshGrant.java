package com.atlas.core.auth.application;

import java.time.Instant;
import java.util.UUID;

/**
 * A refresh token handed to the client. The value is shown once; only its hash is stored.
 *
 * @param sessionId the sign-in session the token belongs to (the access token's sid claim)
 */
public record RefreshGrant(UUID sessionId, String token, Instant expiresAt) {}
