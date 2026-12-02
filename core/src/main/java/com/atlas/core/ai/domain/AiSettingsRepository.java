package com.atlas.core.ai.domain;

import java.util.Optional;
import java.util.UUID;

public interface AiSettingsRepository {

    Optional<AiSettings> findForTenant(UUID tenantId);

    AiSettings save(AiSettings settings);

    void delete(AiSettings settings);
}
