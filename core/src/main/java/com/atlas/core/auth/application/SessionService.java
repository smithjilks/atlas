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
import java.util.Objects;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Sign-up, sign-in, refresh and tenant switching. Each step runs its own short transactions: the
 * parts after the password (or refresh token) check run as the user, so row-level security
 * applies to them too.
 *
 * <p>Signing in starts a sign-in session and returns a short-lived access token plus a refresh
 * token. Refreshing swaps the refresh token for the next one and a new access token in the
 * session's tenant. Switching tenants moves the session, so later refreshes stay there.
 */
@Service
public class SessionService {

    private final Accounts accounts;
    private final Memberships memberships;
    private final Invitations invitations;
    private final TokenIssuer tokens;
    private final SignInSessions signIns;
    private final CurrentSignIn currentSignIn;

    SessionService(
            Accounts accounts,
            Memberships memberships,
            Invitations invitations,
            TokenIssuer tokens,
            SignInSessions signIns,
            CurrentSignIn currentSignIn) {
        this.accounts = accounts;
        this.memberships = memberships;
        this.invitations = invitations;
        this.tokens = tokens;
        this.signIns = signIns;
        this.currentSignIn = currentSignIn;
    }

    /** Creates an account and signs it in. New accounts belong to no tenant yet. */
    public SignedInSession signUp(String email, String displayName, String password) {
        var account = accounts.register(email, displayName, password);
        return Sessions.callAs(Session.ofUser(account.id()), () -> start(account.id(), null, List.of()));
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
        return Sessions.callAs(Session.ofUser(account.id()), () -> {
            var membership = join(account, token);
            return start(account.id(), membership, memberships.forUser(account.id()));
        });
    }

    /** Accepts an invite link as the signed-in user and switches to that tenant. */
    public SignedInSession acceptInvitation(String token) {
        var userId = Sessions.require().userId();
        var membership = join(account(userId), token);
        return moveTo(userId, membership, memberships.forUser(userId));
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
            return start(verified.id(), current.orElse(null), tenants);
        });
    }

    /**
     * Swaps a refresh token for the next one and a new access token. The access token is for the
     * session's tenant, or the user's first tenant if they have since left or been removed from it.
     *
     * @throws InvalidRefreshTokenException if the user must sign in again
     */
    public SignedInSession refresh(String refreshToken) {
        var refreshed = signIns.refresh(refreshToken);
        var userId = refreshed.userId();
        var sessionId = refreshed.grant().sessionId();
        return Sessions.callAs(Session.ofUser(userId), () -> {
            var tenants = memberships.forUser(userId);
            var current = find(tenants, refreshed.tenantId())
                    .or(() -> tenants.stream().findFirst());
            var tenantId = current.map(TenantMembership::tenantId).orElse(null);
            if (!Objects.equals(tenantId, refreshed.tenantId())) {
                signIns.moveTo(sessionId, tenantId);
            }
            var token = tokens.issue(userId, tenantId, sessionId);
            return new SignedInSession(token, refreshed.grant(), account(userId), current.orElse(null), tenants);
        });
    }

    /** Ends the sign-in session a refresh token belongs to. */
    public void signOut(String refreshToken) {
        signIns.end(refreshToken);
    }

    /** A new token for another tenant the current user belongs to. */
    public SignedInSession switchTenant(UUID tenantId) {
        var userId = Sessions.require().userId();
        var tenants = memberships.forUser(userId);
        var target = find(tenants, tenantId).orElseThrow(NotAMemberException::new);
        accounts.rememberTenant(userId, tenantId);
        return moveTo(userId, target, tenants);
    }

    /** The current session, without issuing a new token. */
    public SignedInSession describe() {
        var session = Sessions.require();
        var tenants = memberships.forUser(session.userId());
        var current =
                session.tenant().flatMap(tenantId -> find(tenants, tenantId)).orElse(null);
        return new SignedInSession(null, null, account(session.userId()), current, tenants);
    }

    private TenantMembership join(AccountView account, String token) {
        var membership = invitations.accept(token, account.id(), account.email());
        accounts.rememberTenant(account.id(), membership.tenantId());
        return membership;
    }

    /** A new sign-in session: access and refresh tokens. Runs as the user. */
    private SignedInSession start(UUID userId, TenantMembership tenant, List<TenantMembership> tenants) {
        var tenantId = tenant == null ? null : tenant.tenantId();
        var refresh = signIns.start(tenantId);
        var token = tokens.issue(userId, tenantId, refresh.sessionId());
        return new SignedInSession(token, refresh, account(userId), tenant, tenants);
    }

    /** Moves the current sign-in session to a tenant and issues an access token for it. */
    private SignedInSession moveTo(UUID userId, TenantMembership tenant, List<TenantMembership> tenants) {
        var sessionId = currentSignIn.sessionId().orElse(null);
        if (sessionId != null) {
            signIns.moveTo(sessionId, tenant.tenantId());
        }
        var token = tokens.issue(userId, tenant.tenantId(), sessionId);
        return new SignedInSession(token, null, account(userId), tenant, tenants);
    }

    private AccountView account(UUID userId) {
        return accounts.find(userId).orElseThrow(() -> new IllegalStateException("Signed-in account not found"));
    }

    private static Optional<TenantMembership> find(List<TenantMembership> tenants, UUID tenantId) {
        return tenants.stream().filter(t -> t.tenantId().equals(tenantId)).findFirst();
    }
}
