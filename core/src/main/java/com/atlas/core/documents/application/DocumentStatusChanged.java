package com.atlas.core.documents.application;

import java.time.Instant;
import java.util.UUID;

/**
 * Integration event from the ingestion worker: it finished with a document version, either
 * parsing it or giving up. Part of the contract with the worker, like {@link DocumentUploaded}.
 *
 * @param contentHash the version of the file the news is about
 * @param status {@code PARSED} or {@code FAILED}
 * @param pageCount pages found, for a parsed PDF; null otherwise
 * @param reason why processing failed; null when parsed
 */
public record DocumentStatusChanged(
        int version,
        UUID documentId,
        UUID tenantId,
        String contentHash,
        String status,
        Integer pageCount,
        String reason,
        Instant occurredAt) {

    public static final String EVENT_TYPE = "DocumentStatusChanged";
}
