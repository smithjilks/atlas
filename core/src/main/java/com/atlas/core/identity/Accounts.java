package com.atlas.core.identity;

import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Public API of the identity module: global user accounts and their credentials. */
public interface Accounts {

    /**
     * Creates an account.
     *
     * @throws EmailAlreadyRegisteredException if an account with that email exists
     * @throws IllegalArgumentException if the email or name is invalid
     */
    AccountView register(String email, String displayName, String rawPassword);

    /** The account's id and last tenant if the password matches; empty otherwise, never which part failed. */
    Optional<VerifiedAccount> verify(String email, String rawPassword);

    /** The account, if the current session may see it. */
    Optional<AccountView> find(UUID accountId);

    /** The accounts among these ids that the current session may see, in no particular order. */
    List<AccountView> findAll(Collection<UUID> accountIds);

    /** Records the tenant the user is working in, so the next sign-in starts there. */
    void rememberTenant(UUID accountId, UUID tenantId);

    record VerifiedAccount(UUID id, UUID lastTenantId) {}
}
