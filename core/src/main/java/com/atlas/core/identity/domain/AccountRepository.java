package com.atlas.core.identity.domain;

import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for accounts. Reads are limited by row-level security to what the session may see. */
public interface AccountRepository {

    Account save(Account account);

    Optional<Account> findById(UUID id);

    List<Account> findAllById(Collection<UUID> ids);

    /**
     * Credentials for an email, looked up before anyone is signed in. This is the one read that
     * isn't limited to the session, so it returns only what checking a password needs.
     */
    Optional<StoredCredentials> findCredentials(EmailAddress email);

    record StoredCredentials(UUID accountId, String passwordHash, UUID lastTenantId) {}
}
