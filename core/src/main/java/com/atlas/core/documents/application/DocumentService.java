package com.atlas.core.documents.application;

import com.atlas.core.documents.domain.Document;
import com.atlas.core.documents.domain.Document.StoredFile;
import com.atlas.core.documents.domain.DocumentFormat;
import com.atlas.core.documents.domain.DocumentRepository;
import com.atlas.core.shared.Ids;
import com.atlas.core.shared.Outbox;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionOperations;

/**
 * Uploading documents to the current tenant and listing them. Uploads need DOCUMENTS_WRITE,
 * reading needs DOCUMENTS_READ.
 *
 * <p>An upload hashes the file, stores it in object storage, then records it. The file goes to
 * storage before the transaction starts, so no database connection is held during the transfer.
 * Files are stored by tenant and hash: a tenant holds each file once, so uploading the same bytes
 * again returns the existing document, and a failed upload retried later overwrites the same key
 * with the same bytes.
 */
@Service
public class DocumentService {

    private final DocumentRepository documents;
    private final FileStore files;
    private final Outbox outbox;
    private final TransactionOperations transactions;
    private final Clock clock = Clock.systemUTC();

    DocumentService(DocumentRepository documents, FileStore files, Outbox outbox, TransactionOperations transactions) {
        this.documents = documents;
        this.files = files;
        this.outbox = outbox;
        this.transactions = transactions;
    }

    @PreAuthorize("hasAuthority('DOCUMENTS_WRITE')")
    public Upload upload(UploadedFile upload) {
        var session = Sessions.require();
        var tenantId = Sessions.requireTenant();
        var filename = Document.validFilename(upload.filename());
        var format = DocumentFormat.ofFilename(filename)
                .orElseThrow(() -> new UnsupportedFormatException("Upload a PDF, Word (.docx) or HTML file"));
        var hash = ContentHash.of(upload.content());

        var existing = existing(tenantId, hash);
        if (existing.isPresent()) {
            return new Upload(existing.get(), false);
        }
        var file = new StoredFile(filename, format, upload.sizeBytes(), hash, storageKey(tenantId, hash));
        files.put(file.storageKey(), format.contentType(), file.sizeBytes(), upload.content());
        try {
            var document = transactions.execute(status -> {
                var added = documents.add(
                        Document.uploaded(Ids.newId(), tenantId, file, session.userId(), clock.instant()));
                outbox.publish(
                        tenantId,
                        DocumentUploaded.AGGREGATE_TYPE,
                        added.id().toString(),
                        DocumentUploaded.EVENT_TYPE,
                        DocumentUploaded.of(added));
                return added;
            });
            return new Upload(document, true);
        } catch (DataIntegrityViolationException e) {
            // The same file was uploaded concurrently and the other request recorded it first.
            return existing(tenantId, hash)
                    .map(document -> new Upload(document, false))
                    .orElseThrow(() -> e);
        }
    }

    @PreAuthorize("hasAuthority('DOCUMENTS_READ')")
    public List<Document> list() {
        var tenantId = Sessions.requireTenant();
        return transactions.execute(status -> documents.findInTenant(tenantId));
    }

    @PreAuthorize("hasAuthority('DOCUMENTS_READ')")
    public Optional<Document> find(UUID id) {
        Sessions.requireTenant();
        return transactions.execute(status -> documents.findById(id));
    }

    private Optional<Document> existing(UUID tenantId, String hash) {
        return transactions.execute(status -> documents.findByContentHash(tenantId, hash));
    }

    private static String storageKey(UUID tenantId, String hash) {
        return "tenants/%s/documents/%s".formatted(tenantId, hash);
    }
}
