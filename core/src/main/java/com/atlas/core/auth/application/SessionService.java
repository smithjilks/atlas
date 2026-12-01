package com.atlas.core.auth.application;

import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.Memberships;
import com.atlas.core.tenancy.TenantMembership;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Sign-up, sign-in and tenant switching. Each step runs its own short transactions: the parts
 * after the password check run as the user, so row-level security applies to them too.
 */
@Service
public class SessionService {

    private final Accounts accounts;
    private final Memberships memberships;
    private final TokenIssuer tokens;

    SessionService(Accounts accounts, Memberships memberships, TokenIssuer tokens) {
        this.accounts = accounts;
        this.memberships = memberships;
        this.tokens = tokens;
    }

    /** Creates an account and signs it in. New accounts belong to no tenant yet. */
    public SignedInSession signUp(String email, String displayName, String password) {
        var account = accounts.register(email, displayName, password);
        return new SignedInSession(tokens.issue(account.id(), null), account, null, List.of());
    }

    /** Signs in to the tenant the user last worked in, or their first one if that is gone. */
    public SignedInSession signIn(String email, String password) {
        var verified = accounts.verify(email, password).orElseThrow(InvalidCredentialsException::new);
        return Sessions.callAs(Session.ofUser(verified.id()), () -> {
            var tenants = memberships.forUser(verified.id());
            var current = find(tenants, verified.lastTenantId())
                    .or(() -> tenants.stream().findFirst());
            current.filter(tenant -> !tenant.tenantId().equals(verified.lastTenantId()))
                    .ifPresent(tenant -> accounts.rememberTenant(verified.id(), tenant.tenantId()));
            return issue(verified.id(), current.orElse(null), tenants);
        });
    }

    /** A new token for another tenant the current user belongs to. */
    public SignedInSession switchTenant(UUID tenantId) {
        var userId = Sessions.require().userId();
        var tenants = memberships.forUser(userId);
        var target = find(tenants, tenantId).orElseThrow(NotAMemberException::new);
        accounts.rememberTenant(userId, tenantId);
        return issue(userId, target, tenants);
    }

    /** The current session, without issuing a new token. */
    public SignedInSession describe() {
        var session = Sessions.require();
        var tenants = memberships.forUser(session.userId());
        var current =
                session.tenant().flatMap(tenantId -> find(tenants, tenantId)).orElse(null);
        return new SignedInSession(null, account(session.userId()), current, tenants);
    }

    private SignedInSession issue(UUID userId, TenantMembership tenant, List<TenantMembership> tenants) {
        var token = tokens.issue(userId, tenant == null ? null : tenant.tenantId());
        return new SignedInSession(token, account(userId), tenant, tenants);
    }

    private AccountView account(UUID userId) {
        return accounts.find(userId).orElseThrow(() -> new IllegalStateException("Signed-in account not found"));
    }

    private static Optional<TenantMembership> find(List<TenantMembership> tenants, UUID tenantId) {
        return tenants.stream().filter(t -> t.tenantId().equals(tenantId)).findFirst();
    }
}
