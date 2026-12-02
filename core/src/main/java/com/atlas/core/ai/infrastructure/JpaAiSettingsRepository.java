package com.atlas.core.ai.infrastructure;

import com.atlas.core.ai.domain.AiSettings;
import com.atlas.core.ai.domain.AiSettingsRepository;
import jakarta.persistence.EntityManager;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

@Repository
class JpaAiSettingsRepository implements AiSettingsRepository {

    private final EntityManager entityManager;

    JpaAiSettingsRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public Optional<AiSettings> findForTenant(UUID tenantId) {
        return Optional.ofNullable(entityManager.find(AiSettings.class, tenantId));
    }

    @Override
    public AiSettings save(AiSettings settings) {
        return entityManager.contains(settings) ? settings : entityManager.merge(settings);
    }

    @Override
    public void delete(AiSettings settings) {
        entityManager.remove(settings);
    }
}
