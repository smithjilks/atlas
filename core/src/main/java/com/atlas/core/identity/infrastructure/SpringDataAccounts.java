package com.atlas.core.identity.infrastructure;

import com.atlas.core.identity.domain.Account;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

interface SpringDataAccounts extends JpaRepository<Account, UUID> {}
