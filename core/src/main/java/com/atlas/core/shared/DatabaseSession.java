package com.atlas.core.shared;

import java.util.UUID;

/**
 * Re-scopes the current database transaction to another tenant. Needed only by flows that bring a
 * tenant into the user's reach inside one transaction: creating a tenant (then adding its first
 * admin) and accepting an invite (then adding the membership). Everything else gets its tenant
 * from the {@link Session} when the transaction starts.
 */
public interface DatabaseSession {

    /** Scopes the rest of the current transaction to the tenant. Requires an active transaction. */
    void enterTenant(UUID tenantId);
}
