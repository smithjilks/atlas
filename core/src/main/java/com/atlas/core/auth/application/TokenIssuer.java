package com.atlas.core.auth.application;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

/** Issues signed access tokens and publishes the keys that verify them. */
public interface TokenIssuer {

    /** Name of the claim holding the tenant a token is scoped to. */
    String TENANT_CLAIM = "tid";

    /** Name of the claim holding the sign-in session a token was issued for. */
    String SESSION_CLAIM = "sid";

    /**
     * A token for the user, scoped to the tenant.
     *
     * @param tenantId the tenant, or {@code null} for a token that isn't scoped to one yet
     * @param sessionId the sign-in session the token belongs to
     */
    IssuedToken issue(UUID userId, UUID tenantId, UUID sessionId);

    /** The public keys as a JSON Web Key Set, for services that verify tokens (the gateway). */
    Map<String, Object> publicKeys();

    record IssuedToken(String value, Instant expiresAt) {}
}
