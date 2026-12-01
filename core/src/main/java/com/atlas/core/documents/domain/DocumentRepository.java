package com.atlas.core.documents.domain;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Persistence port for documents. Row-level security limits it to the current tenant. */
public interface DocumentRepository {

    Document add(Document document);

    Optional<Document> findById(UUID id);

    /** The tenant's copy of a file with these bytes, if it has one. */
    Optional<Document> findByContentHash(UUID tenantId, String contentHash);

    /** The tenant's documents, newest first. */
    List<Document> findInTenant(UUID tenantId);
}
