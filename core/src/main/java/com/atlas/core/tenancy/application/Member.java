package com.atlas.core.tenancy.application;

import com.atlas.core.tenancy.Role;
import java.time.Instant;
import java.util.UUID;

/** Someone in the current tenant, with the account details the member list shows. */
public record Member(UUID userId, String email, String displayName, Role role, Instant joinedAt) {}
