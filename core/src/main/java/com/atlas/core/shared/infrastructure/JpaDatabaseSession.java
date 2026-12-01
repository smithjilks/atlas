package com.atlas.core.shared.infrastructure;

import com.atlas.core.shared.DatabaseSession;
import jakarta.persistence.EntityManager;
import java.util.UUID;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronizationManager;

@Component
class JpaDatabaseSession implements DatabaseSession {

    private final EntityManager entityManager;

    JpaDatabaseSession(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public void enterTenant(UUID tenantId) {
        if (!TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("enterTenant needs an active transaction");
        }
        PostgresSessionSettings.applyTenant(entityManager, tenantId);
    }
}
