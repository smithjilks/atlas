package com.atlas.core.documents.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.HexFormat;
import java.util.UUID;

/**
 * A file in a tenant's knowledge base. The bytes live in object storage under {@link #storageKey()};
 * this records what the file is and how far processing has got.
 */
@Entity
@Table(name = "documents")
public class Document {

    private static final int MAX_FILENAME_LENGTH = 255;
    private static final int SHA256_HEX_LENGTH = 64;

    @Id
    private UUID id;

    @Column(name = "tenant_id", updatable = false)
    private UUID tenantId;

    private String filename;

    @Column(name = "content_type", updatable = false)
    private String contentType;

    @Column(name = "size_bytes", updatable = false)
    private long sizeBytes;

    @Column(name = "content_hash", updatable = false)
    private String contentHash;

    @Column(name = "storage_key", updatable = false)
    private String storageKey;

    @Enumerated(EnumType.STRING)
    private DocumentStatus status;

    @Column(name = "failure_reason")
    private String failureReason;

    @Column(name = "page_count")
    private Integer pageCount;

    @Column(name = "uploaded_by", updatable = false)
    private UUID uploadedBy;

    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at")
    private Instant updatedAt;

    protected Document() {}

    private Document(UUID id, UUID tenantId, StoredFile file, UUID uploadedBy, Instant now) {
        this.id = id;
        this.tenantId = tenantId;
        this.filename = file.filename();
        this.contentType = file.format().contentType();
        this.sizeBytes = file.sizeBytes();
        this.contentHash = file.contentHash();
        this.storageKey = file.storageKey();
        this.status = DocumentStatus.UPLOADED;
        this.uploadedBy = uploadedBy;
        this.createdAt = now;
        this.updatedAt = now;
    }

    /** A document for a file that has just been stored, waiting to be processed. */
    public static Document uploaded(UUID id, UUID tenantId, StoredFile file, UUID uploadedBy, Instant now) {
        return new Document(id, tenantId, file, uploadedBy, now);
    }

    /**
     * Records that processing extracted the document's text. Only an uploaded document can move
     * on; anything else (a repeat of the same news, or news arriving late) changes nothing.
     *
     * @return whether the document changed
     */
    public boolean markParsed(Integer pageCount, Instant now) {
        if (status != DocumentStatus.UPLOADED) {
            return false;
        }
        this.status = DocumentStatus.PARSED;
        this.pageCount = pageCount;
        this.updatedAt = now;
        return true;
    }

    /**
     * Records that processing gave up on the document. Same rule as {@link #markParsed}.
     *
     * @return whether the document changed
     */
    public boolean markFailed(String reason, Instant now) {
        if (status != DocumentStatus.UPLOADED) {
            return false;
        }
        this.status = DocumentStatus.FAILED;
        this.failureReason = reason == null || reason.isBlank() ? "Processing failed" : reason.strip();
        this.updatedAt = now;
        return true;
    }

    public UUID id() {
        return id;
    }

    public UUID tenantId() {
        return tenantId;
    }

    public String filename() {
        return filename;
    }

    public String contentType() {
        return contentType;
    }

    public long sizeBytes() {
        return sizeBytes;
    }

    public String contentHash() {
        return contentHash;
    }

    public String storageKey() {
        return storageKey;
    }

    public DocumentStatus status() {
        return status;
    }

    public String failureReason() {
        return failureReason;
    }

    public Integer pageCount() {
        return pageCount;
    }

    public UUID uploadedBy() {
        return uploadedBy;
    }

    public Instant createdAt() {
        return createdAt;
    }

    public Instant updatedAt() {
        return updatedAt;
    }

    /**
     * A file as it sits in object storage, validated: a name to show, a readable format, a size
     * and the SHA-256 of its bytes.
     */
    public record StoredFile(
            String filename, DocumentFormat format, long sizeBytes, String contentHash, String storageKey) {

        public StoredFile {
            filename = validFilename(filename);
            if (format == null) {
                throw new IllegalArgumentException("A document needs a format");
            }
            if (sizeBytes <= 0) {
                throw new IllegalArgumentException("The file is empty");
            }
            if (contentHash == null || contentHash.length() != SHA256_HEX_LENGTH || !isHex(contentHash)) {
                throw new IllegalArgumentException("A content hash is a SHA-256 in hex");
            }
            if (storageKey == null || storageKey.isBlank()) {
                throw new IllegalArgumentException("A document needs a storage key");
            }
        }

        private static boolean isHex(String value) {
            return value.chars().allMatch(HexFormat::isHexDigit);
        }
    }

    /**
     * The name to show: the last path segment (browsers may send a full path), trimmed, with
     * control characters removed.
     */
    public static String validFilename(String filename) {
        var name = filename == null ? "" : filename;
        name = name.substring(Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\')) + 1);
        name = name.replaceAll("\\p{Cntrl}", "").strip();
        if (name.isEmpty() || name.length() > MAX_FILENAME_LENGTH) {
            throw new IllegalArgumentException(
                    "A file name is required (at most " + MAX_FILENAME_LENGTH + " characters)");
        }
        return name;
    }
}
