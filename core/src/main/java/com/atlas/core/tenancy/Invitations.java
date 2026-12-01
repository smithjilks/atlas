package com.atlas.core.tenancy;

import java.util.UUID;

/** Public API for invite links: what a link offers, and accepting it. Used by sign-up and sign-in flows. */
public interface Invitations {

    /**
     * What an invite link offers, without signing in.
     *
     * @throws InvitationException if the link is unknown
     */
    InvitationPreview preview(String token);

    /**
     * Makes the signed-in user a member of the invitation's tenant. The account's email must be
     * the one the invitation was sent to. Accepting as someone who is already a member keeps their
     * current role.
     *
     * @throws InvitationException if the link is unknown, expired, used, or for another email
     */
    TenantMembership accept(String token, UUID userId, String accountEmail);

    record InvitationPreview(String tenantName, String email, Role role, Status status) {
        public enum Status {
            PENDING,
            EXPIRED,
            ACCEPTED
        }
    }
}
