package com.atlas.core.tenancy.application;

import static com.atlas.core.tenancy.InvitationException.Reason.ALREADY_ACCEPTED;
import static com.atlas.core.tenancy.InvitationException.Reason.ALREADY_INVITED;
import static com.atlas.core.tenancy.InvitationException.Reason.EXPIRED;
import static com.atlas.core.tenancy.InvitationException.Reason.NOT_FOUND;
import static com.atlas.core.tenancy.InvitationException.Reason.WRONG_ACCOUNT;

import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.shared.DatabaseSession;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.InvitationException;
import com.atlas.core.tenancy.Invitations;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.domain.Invitation;
import com.atlas.core.tenancy.domain.InvitationRepository;
import com.atlas.core.tenancy.domain.InvitationRepository.InvitationLookup;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import com.atlas.core.tenancy.domain.Tenant;
import com.atlas.core.tenancy.domain.TenantRepository;
import java.time.Clock;
import java.time.Duration;
import java.util.List;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Inviting people to the current tenant, and accepting invites. Managing invitations needs
 * MEMBERS_MANAGE; reading a link and accepting it only needs the link (and the right account).
 */
@Service
public class InvitationService implements Invitations {

    private final InvitationRepository invitations;
    private final MembershipRepository memberships;
    private final TenantRepository tenants;
    private final Accounts accounts;
    private final InvitationTokens tokens;
    private final DatabaseSession database;
    private final ApplicationEventPublisher events;
    private final Duration validFor;
    private final Clock clock = Clock.systemUTC();

    InvitationService(
            InvitationRepository invitations,
            MembershipRepository memberships,
            TenantRepository tenants,
            Accounts accounts,
            InvitationTokens tokens,
            DatabaseSession database,
            ApplicationEventPublisher events,
            @Value("${atlas.invitations.valid-for:7d}") Duration validFor) {
        this.invitations = invitations;
        this.memberships = memberships;
        this.tenants = tenants;
        this.accounts = accounts;
        this.tokens = tokens;
        this.database = database;
        this.events = events;
        this.validFor = validFor;
    }

    @Transactional
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public Invitation invite(String email, Role role) {
        var session = Sessions.require();
        var tenantId = session.tenant().orElseThrow(() -> new IllegalStateException("No current tenant"));
        var address = Invitation.canonicalEmail(email);
        if (invitations.findPending(tenantId, address).isPresent()) {
            throw new InvitationException(
                    ALREADY_INVITED, "This email already has a pending invitation; resend it instead");
        }
        var now = clock.instant();
        var invitation = Invitation.pending(tenantId, address, role, session.userId(), now, now.plus(validFor));
        issueToken(invitation);
        return invitations.add(invitation);
    }

    @Transactional(readOnly = true)
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public List<Invitation> pending() {
        var tenantId = Sessions.require().tenant().orElseThrow();
        return invitations.findPendingInTenant(tenantId);
    }

    /** Sends the invitation again with a fresh expiry. The previous link stops working. */
    @Transactional
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public Invitation resend(UUID invitationId) {
        var invitation = pendingInvitation(invitationId);
        invitation.renew(clock.instant().plus(validFor));
        issueToken(invitation);
        return invitation;
    }

    @Transactional
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public void cancel(UUID invitationId) {
        invitations.delete(pendingInvitation(invitationId));
    }

    @Override
    @Transactional(readOnly = true)
    public InvitationPreview preview(String token) {
        var lookup = lookup(token);
        var status = lookup.acceptedAt() != null
                ? InvitationPreview.Status.ACCEPTED
                : clock.instant().isBefore(lookup.expiresAt())
                        ? InvitationPreview.Status.PENDING
                        : InvitationPreview.Status.EXPIRED;
        return new InvitationPreview(lookup.tenantName(), lookup.email(), lookup.role(), status);
    }

    @Override
    @Transactional
    public TenantMembership accept(String token, UUID userId, String accountEmail) {
        var lookup = lookup(token);
        var now = clock.instant();
        if (lookup.acceptedAt() != null) {
            throw new InvitationException(ALREADY_ACCEPTED, "This invitation has already been used");
        }
        if (!now.isBefore(lookup.expiresAt())) {
            throw new InvitationException(EXPIRED, "This invitation has expired; ask for a new one");
        }
        if (!lookup.email().equals(Invitation.canonicalEmail(accountEmail))) {
            throw new InvitationException(WRONG_ACCOUNT, "This invitation was sent to a different email address");
        }
        // The invitee isn't in the tenant yet; scope the rest of the transaction to it so row-level
        // security lets us record the acceptance and add the membership.
        database.enterTenant(lookup.tenantId());
        invitations.findById(lookup.id()).orElseThrow().accept(now);
        var role = memberships
                .find(lookup.tenantId(), userId)
                .map(Membership::role)
                .orElseGet(() -> {
                    memberships.add(Membership.of(lookup.tenantId(), userId, lookup.role()));
                    return lookup.role();
                });
        return new TenantMembership(lookup.tenantId(), lookup.tenantName(), role);
    }

    private void issueToken(Invitation invitation) {
        invitation.useTokenHash(tokens.hash(tokens.tokenFor(invitation.id(), invitation.expiresAt())));
        var tenantName =
                tenants.findById(invitation.tenantId()).map(Tenant::name).orElseThrow();
        var inviterName = accounts.find(invitation.invitedBy())
                .map(AccountView::displayName)
                .orElse("A teammate");
        events.publishEvent(new InvitationIssued(
                invitation.id(),
                invitation.email(),
                invitation.role(),
                tenantName,
                inviterName,
                invitation.expiresAt()));
    }

    private Invitation pendingInvitation(UUID invitationId) {
        var invitation = invitations
                .findById(invitationId)
                .orElseThrow(() -> new InvitationException(NOT_FOUND, "No such invitation"));
        if (invitation.isAccepted()) {
            throw new InvitationException(ALREADY_ACCEPTED, "This invitation has already been used");
        }
        return invitation;
    }

    private InvitationLookup lookup(String token) {
        if (token == null || token.isBlank()) {
            throw new InvitationException(NOT_FOUND, "This invitation link isn't valid");
        }
        return invitations
                .lookup(tokens.hash(token))
                .orElseThrow(() -> new InvitationException(NOT_FOUND, "This invitation link isn't valid"));
    }
}
