package com.atlas.core.shared.infrastructure;

import com.atlas.core.shared.Sessions;
import jakarta.persistence.EntityManager;
import java.sql.SQLException;
import org.jspecify.annotations.NullMarked;
import org.jspecify.annotations.Nullable;
import org.springframework.orm.jpa.vendor.HibernateJpaDialect;
import org.springframework.transaction.TransactionDefinition;

/**
 * Starts every JPA transaction scoped to the current {@link com.atlas.core.shared.Session}, so
 * row-level security applies to everything the transaction does. With no session bound, nothing
 * is set and the policies match no tenant data.
 *
 * <p>Hooked into the dialect rather than the transaction manager because a failure here is then
 * handled by the transaction manager's own failed-begin cleanup.
 */
@NullMarked
class SessionAwareJpaDialect extends HibernateJpaDialect {

    @Override
    public @Nullable Object beginTransaction(EntityManager entityManager, TransactionDefinition definition)
            throws SQLException {
        Object transactionData = super.beginTransaction(entityManager, definition);
        Sessions.current()
                .ifPresent(
                        session -> PostgresSessionSettings.apply(entityManager, session.userId(), session.tenantId()));
        return transactionData;
    }
}
