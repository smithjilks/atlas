package com.atlas.core.auth.application;

import com.atlas.core.identity.AccountView;
import com.atlas.core.tenancy.TenantMembership;
import java.util.List;
import java.util.Optional;

/**
 * Everything a client needs after signing in or switching tenants.
 *
 * @param token the new access token, or {@code null} when describing an existing session
 * @param refresh the new refresh token, when a sign-in starts or is refreshed; otherwise {@code null}
 * @param currentTenant the tenant the token is scoped to, or {@code null} if none yet
 * @param tenants every tenant the user belongs to, for the tenant switcher
 */
public record SignedInSession(
        TokenIssuer.IssuedToken token,
        RefreshGrant refresh,
        AccountView user,
        TenantMembership currentTenant,
        List<TenantMembership> tenants) {

    public Optional<TenantMembership> tenant() {
        return Optional.ofNullable(currentTenant);
    }
}
