package com.atlas.core;

import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;

/** The test object store's documents bucket, for checking what the app stored. */
public record TestBucket(S3Client s3, String bucket) implements AutoCloseable {

    /** The object's bytes, or null if there is none under the key. */
    public byte[] read(String key) {
        try {
            return s3.getObjectAsBytes(request -> request.bucket(bucket).key(key))
                    .asByteArray();
        } catch (NoSuchKeyException e) {
            return null;
        }
    }

    @Override
    public void close() {
        s3.close();
    }
}
