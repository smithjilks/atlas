package com.atlas.core.documents.domain;

/** Where a document is in processing. */
public enum DocumentStatus {
    /** Stored and waiting to be processed. */
    UPLOADED,
    /** Its text and structure have been extracted. */
    PARSED,
    /** Processing gave up on it; {@link Document#failureReason()} says why. */
    FAILED
}
