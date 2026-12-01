package com.atlas.core.tenancy.application;

import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.domain.AdminPolicy;
import com.atlas.core.tenancy.domain.Membership;
import com.atlas.core.tenancy.domain.MembershipRepository;
import java.util.List;
import java.util.UUID;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * The people in the current tenant. Anyone in the tenant can see who else is; changing roles and
 * removing people needs MEMBERS_MANAGE. Changes apply from the affected user's next request,
 * because each request re-reads the membership.
 */
@Service
public class MemberService {

    private final MembershipRepository memberships;
    private final Accounts accounts;

    MemberService(MembershipRepository memberships, Accounts accounts) {
        this.memberships = memberships;
        this.accounts = accounts;
    }

    @Transactional(readOnly = true)
    public List<Member> members() {
        var all = memberships.findAllInTenant(currentTenant());
        var accountsById = accounts.findAll(all.stream().map(Membership::userId).toList()).stream()
                .collect(Collectors.toMap(AccountView::id, Function.identity()));
        return all.stream()
                .filter(membership -> accountsById.containsKey(membership.userId()))
                .map(membership -> member(membership, accountsById.get(membership.userId())))
                .toList();
    }

    @Transactional
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public Member changeRole(UUID userId, Role role) {
        if (role == null) {
            throw new IllegalArgumentException("A role is required");
        }
        var tenantId = currentTenant();
        var admins = memberships.lockAdmins(tenantId);
        var membership = membership(tenantId, userId);
        if (role != Role.ADMIN) {
            AdminPolicy.requireAnotherAdmin(admins, userId);
        }
        membership.changeRole(role);
        return member(membership, accounts.find(userId).orElseThrow(NoSuchMemberException::new));
    }

    @Transactional
    @PreAuthorize("hasAuthority('MEMBERS_MANAGE')")
    public void remove(UUID userId) {
        removeFromCurrentTenant(userId);
    }

    /** The signed-in user leaves the current tenant. Needs no permission, but the last admin can't. */
    @Transactional
    public void leave() {
        removeFromCurrentTenant(Sessions.require().userId());
    }

    private void removeFromCurrentTenant(UUID userId) {
        var tenantId = currentTenant();
        var admins = memberships.lockAdmins(tenantId);
        var membership = membership(tenantId, userId);
        AdminPolicy.requireAnotherAdmin(admins, userId);
        memberships.remove(membership);
    }

    private Membership membership(UUID tenantId, UUID userId) {
        return memberships.find(tenantId, userId).orElseThrow(NoSuchMemberException::new);
    }

    private static UUID currentTenant() {
        return Sessions.require().tenant().orElseThrow(() -> new IllegalStateException("No current tenant"));
    }

    private static Member member(Membership membership, AccountView account) {
        return new Member(
                membership.userId(), account.email(), account.displayName(), membership.role(), membership.joinedAt());
    }
}
