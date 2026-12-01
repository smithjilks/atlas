package com.atlas.core.tenancy.application;

import com.atlas.core.tenancy.Role;
import java.time.Instant;
import java.util.UUID;

/**
 * An invitation was created or renewed and its email should go out. Published inside the
 * transaction and stored by Spring Modulith until the email is sent, so it is retried if the
 * mail server is down. Carries no token: the sender derives it.
 */
public record InvitationIssued(
        UUID invitationId, String email, Role role, String tenantName, String inviterName, Instant expiresAt) {}
