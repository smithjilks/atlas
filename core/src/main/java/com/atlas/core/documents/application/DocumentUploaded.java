package com.atlas.core.documents.application;

import com.atlas.core.documents.domain.Document;
import java.time.Instant;
import java.util.UUID;

/**
 * Integration event: a new document is stored and waiting to be processed. A claim check: it
 * carries the object storage key rather than the file, so events stay small and the processor
 * fetches the bytes itself.
 *
 * <p>Part of the contract with the ingestion worker; add fields freely, but don't rename or remove
 * them without bumping {@link #VERSION}.
 */
public record DocumentUploaded(
        int version,
        UUID documentId,
        UUID tenantId,
        String filename,
        String contentType,
        long sizeBytes,
        String contentHash,
        String storageKey,
        Instant uploadedAt) {

    public static final String AGGREGATE_TYPE = "document";
    public static final String EVENT_TYPE = "DocumentUploaded";
    public static final int VERSION = 1;

    static DocumentUploaded of(Document document) {
        return new DocumentUploaded(
                VERSION,
                document.id(),
                document.tenantId(),
                document.filename(),
                document.contentType(),
                document.sizeBytes(),
                document.contentHash(),
                document.storageKey(),
                document.createdAt());
    }
}
