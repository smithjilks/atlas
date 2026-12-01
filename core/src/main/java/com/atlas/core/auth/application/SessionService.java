package com.atlas.core.auth.application;

import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.InvitationException;
import com.atlas.core.tenancy.Invitations;
import com.atlas.core.tenancy.Invitations.InvitationPreview.Status;
import com.atlas.core.tenancy.Memberships;
import com.atlas.core.tenancy.TenantMembership;
import java.util.List;
import java.util.Locale;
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
    private final Invitations invitations;
    private final TokenIssuer tokens;

    SessionService(Accounts accounts, Memberships memberships, Invitations invitations, TokenIssuer tokens) {
        this.accounts = accounts;
        this.memberships = memberships;
        this.invitations = invitations;
        this.tokens = tokens;
    }

    /** Creates an account and signs it in. New accounts belong to no tenant yet. */
    public SignedInSession signUp(String email, String displayName, String password) {
        var account = accounts.register(email, displayName, password);
        return new SignedInSession(tokens.issue(account.id(), null), account, null, List.of());
    }

    /**
     * Creates an account from an invite link and signs it in to the inviting tenant. The link is
     * checked before the account is created, so a bad link doesn't leave a stray account.
     */
    public SignedInSession signUpWithInvitation(String email, String displayName, String password, String token) {
        var preview = invitations.preview(token);
        if (preview.status() == Status.EXPIRED) {
            throw new InvitationException(
                    InvitationException.Reason.EXPIRED, "This invitation has expired; ask for a new one");
        }
        if (preview.status() == Status.ACCEPTED) {
            throw new InvitationException(
                    InvitationException.Reason.ALREADY_ACCEPTED, "This invitation has already been used");
        }
        if (email == null || !preview.email().equals(email.strip().toLowerCase(Locale.ROOT))) {
            throw new InvitationException(
                    InvitationException.Reason.WRONG_ACCOUNT,
                    "Sign up with the email address the invitation was sent to");
        }
        var account = accounts.register(email, displayName, password);
        return Sessions.callAs(Session.ofUser(account.id()), () -> join(account, token));
    }

    /** Accepts an invite link as the signed-in user and switches to that tenant. */
    public SignedInSession acceptInvitation(String token) {
        var userId = Sessions.require().userId();
        return join(account(userId), token);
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

    private SignedInSession join(AccountView account, String token) {
        var membership = invitations.accept(token, account.id(), account.email());
        accounts.rememberTenant(account.id(), membership.tenantId());
        return issue(account.id(), membership, memberships.forUser(account.id()));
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
