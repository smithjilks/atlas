package com.atlas.core.documents.application;

/** Port to object storage, where document files live. */
public interface FileStore {

    /** Stores the bytes under the key, replacing whatever was there. */
    void put(String key, String contentType, long sizeBytes, FileContent content);
}
