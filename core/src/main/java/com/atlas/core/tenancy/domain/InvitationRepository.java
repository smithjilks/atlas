package com.atlas.core.tenancy.domain;

import com.atlas.core.tenancy.Role;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for invitations. Row-level security limits it to the current tenant (and invites to the user). */
public interface InvitationRepository {

    /** Stores a new invitation; its token hash must already be set. */
    Invitation add(Invitation invitation);

    Optional<Invitation> findById(UUID id);

    List<Invitation> findPendingInTenant(UUID tenantId);

    Optional<Invitation> findPending(UUID tenantId, String email);

    void delete(Invitation invitation);

    /**
     * The invitation behind a link, found by token hash before anyone is signed in. The only read
     * not limited by the session, so it returns just what showing and accepting the invite needs.
     */
    Optional<InvitationLookup> lookup(String tokenHash);

    record InvitationLookup(
            UUID id,
            UUID tenantId,
            String tenantName,
            String email,
            Role role,
            Instant expiresAt,
            Instant acceptedAt) {}
}
