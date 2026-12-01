package com.atlas.core.documents.application;

import com.atlas.core.documents.domain.DocumentRepository;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionOperations;

/**
 * Applies the ingestion worker's news about a document to it. Runs with no user, as a system
 * session for the document's tenant, so row-level security still confines it to that tenant.
 *
 * <p>Events arrive at least once and possibly late, so applying one is idempotent: news about a
 * document that is gone, about another version of its file, or about a document that has
 * already moved on changes nothing.
 */
@Service
public class DocumentProcessing {

    private static final Logger log = LoggerFactory.getLogger(DocumentProcessing.class);
    private static final int MAX_REASON_LENGTH = 500;

    private final DocumentRepository documents;
    private final TransactionOperations transactions;
    private final Clock clock = Clock.systemUTC();

    DocumentProcessing(DocumentRepository documents, TransactionOperations transactions) {
        this.documents = documents;
        this.transactions = transactions;
    }

    /** @return whether the document changed */
    public boolean apply(DocumentStatusChanged event) {
        return Sessions.callAs(
                Session.system(event.tenantId()),
                () -> Boolean.TRUE.equals(transactions.execute(status -> applyInTenant(event))));
    }

    private boolean applyInTenant(DocumentStatusChanged event) {
        var found = documents.findById(event.documentId());
        if (found.isEmpty()) {
            log.info("Ignoring status for unknown document {}", event.documentId());
            return false;
        }
        var document = found.get();
        if (!document.contentHash().equals(event.contentHash())) {
            log.info("Ignoring status for another version of document {}", event.documentId());
            return false;
        }
        var now = clock.instant();
        return switch (event.status()) {
            case "PARSED" -> document.markParsed(event.pageCount(), now);
            case "FAILED" -> document.markFailed(truncate(event.reason()), now);
            default -> {
                log.warn("Ignoring unknown status {} for document {}", event.status(), event.documentId());
                yield false;
            }
        };
    }

    private static String truncate(String reason) {
        return reason != null && reason.length() > MAX_REASON_LENGTH ? reason.substring(0, MAX_REASON_LENGTH) : reason;
    }
}
