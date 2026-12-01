package com.atlas.core.identity.infrastructure;

import com.atlas.core.identity.domain.Account;
import com.atlas.core.identity.domain.AccountRepository;
import com.atlas.core.identity.domain.EmailAddress;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class JpaAccountRepository implements AccountRepository {

    private final SpringDataAccounts accounts;
    private final JdbcClient jdbc;

    JpaAccountRepository(SpringDataAccounts accounts, JdbcClient jdbc) {
        this.accounts = accounts;
        this.jdbc = jdbc;
    }

    @Override
    public Account save(Account account) {
        // Flush now so a duplicate email fails here, where the caller can report it.
        return accounts.saveAndFlush(account);
    }

    @Override
    public Optional<Account> findById(UUID id) {
        return accounts.findById(id);
    }

    @Override
    public List<Account> findAllById(Collection<UUID> ids) {
        return accounts.findAllById(ids);
    }

    @Override
    public Optional<StoredCredentials> findCredentials(EmailAddress email) {
        return jdbc.sql("select id, password_hash, last_tenant_id from auth_account_by_email(?)")
                .param(email.value())
                .query((rs, row) -> new StoredCredentials(
                        rs.getObject("id", UUID.class),
                        rs.getString("password_hash"),
                        rs.getObject("last_tenant_id", UUID.class)))
                .optional();
    }
}
