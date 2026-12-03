package com.atlas.core.ai.infrastructure;

import com.atlas.core.ai.domain.GuardEvent;
import com.atlas.core.ai.domain.GuardEventRepository;
import jakarta.persistence.EntityManager;
import java.util.List;
import org.springframework.stereotype.Repository;

@Repository
class JpaGuardEventRepository implements GuardEventRepository {

    private final EntityManager entityManager;

    JpaGuardEventRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public GuardEvent save(GuardEvent event) {
        entityManager.persist(event);
        return event;
    }

    @Override
    public List<GuardEvent> recent(int limit) {
        return entityManager
                .createQuery("select e from GuardEvent e order by e.createdAt desc", GuardEvent.class)
                .setMaxResults(limit)
                .getResultList();
    }
}
