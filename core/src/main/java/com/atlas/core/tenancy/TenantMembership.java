package com.atlas.core.tenancy;

import java.util.UUID;

/** A tenant the user belongs to and their role in it. */
public record TenantMembership(UUID tenantId, String tenantName, Role role) {}
