package com.atlas.core.documents.infrastructure;

import com.atlas.core.documents.domain.Document;
import com.atlas.core.documents.domain.DocumentRepository;
import jakarta.persistence.EntityManager;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

@Repository
class JpaDocumentRepository implements DocumentRepository {

    private final EntityManager entityManager;

    JpaDocumentRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public Document add(Document document) {
        entityManager.persist(document);
        return document;
    }

    @Override
    public Optional<Document> findById(UUID id) {
        return Optional.ofNullable(entityManager.find(Document.class, id));
    }

    @Override
    public Optional<Document> findByContentHash(UUID tenantId, String contentHash) {
        return entityManager
                .createQuery("from Document d where d.tenantId = :tenantId and d.contentHash = :hash", Document.class)
                .setParameter("tenantId", tenantId)
                .setParameter("hash", contentHash)
                .getResultStream()
                .findFirst();
    }

    @Override
    public List<Document> findInTenant(UUID tenantId) {
        return entityManager
                .createQuery("from Document d where d.tenantId = :tenantId order by d.createdAt desc", Document.class)
                .setParameter("tenantId", tenantId)
                .getResultList();
    }
}
