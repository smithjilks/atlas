package com.atlas.core.identity.application;

import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.identity.EmailAlreadyRegisteredException;
import com.atlas.core.identity.domain.Account;
import com.atlas.core.identity.domain.AccountRepository;
import com.atlas.core.identity.domain.EmailAddress;
import com.atlas.core.identity.domain.PasswordPolicy;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class AccountService implements Accounts {

    private final AccountRepository accounts;
    private final PasswordHasher hasher;

    /** Checked when the email is unknown, so a wrong email takes as long as a wrong password. */
    private final String decoyHash;

    AccountService(AccountRepository accounts, PasswordHasher hasher) {
        this.accounts = accounts;
        this.hasher = hasher;
        this.decoyHash = hasher.hash(UUID.randomUUID().toString());
    }

    @Override
    @Transactional
    public AccountView register(String email, String displayName, String rawPassword) {
        var address = EmailAddress.of(email);
        PasswordPolicy.check(rawPassword);
        if (accounts.findCredentials(address).isPresent()) {
            throw new EmailAlreadyRegisteredException();
        }
        try {
            return view(accounts.save(Account.register(address, displayName, hasher.hash(rawPassword))));
        } catch (DataIntegrityViolationException raceWithAnotherSignUp) {
            throw new EmailAlreadyRegisteredException();
        }
    }

    @Override
    @Transactional(readOnly = true)
    public Optional<VerifiedAccount> verify(String email, String rawPassword) {
        Optional<AccountRepository.StoredCredentials> credentials;
        try {
            credentials = accounts.findCredentials(EmailAddress.of(email));
        } catch (IllegalArgumentException notAnEmail) {
            credentials = Optional.empty();
        }
        var hash = credentials
                .map(AccountRepository.StoredCredentials::passwordHash)
                .orElse(decoyHash);
        boolean matches = rawPassword != null && hasher.matches(rawPassword, hash);
        return credentials
                .filter(found -> matches)
                .map(found -> new VerifiedAccount(found.accountId(), found.lastTenantId()));
    }

    @Override
    @Transactional(readOnly = true)
    public Optional<AccountView> find(UUID accountId) {
        return accounts.findById(accountId).map(AccountService::view);
    }

    @Override
    @Transactional(readOnly = true)
    public List<AccountView> findAll(Collection<UUID> accountIds) {
        return accounts.findAllById(accountIds).stream()
                .map(AccountService::view)
                .toList();
    }

    @Override
    @Transactional
    public void rememberTenant(UUID accountId, UUID tenantId) {
        accounts.findById(accountId).ifPresent(account -> account.rememberTenant(tenantId));
    }

    private static AccountView view(Account account) {
        return new AccountView(account.id(), account.email().value(), account.displayName());
    }
}
