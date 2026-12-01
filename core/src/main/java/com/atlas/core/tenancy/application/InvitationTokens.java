package com.atlas.core.tenancy.application;

import java.time.Instant;
import java.util.UUID;

/**
 * Invite link tokens. A token is derived from the invitation's id and expiry with a server secret,
 * so it never needs storing: the email sender re-derives it, and the database keeps only its hash.
 * Renewing an invitation changes its expiry, which changes the token and retires the old link.
 */
public interface InvitationTokens {

    String tokenFor(UUID invitationId, Instant expiresAt);

    /** The value stored in invitations.token_hash for a token. */
    String hash(String token);
}
