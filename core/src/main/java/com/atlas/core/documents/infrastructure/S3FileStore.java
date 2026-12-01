package com.atlas.core.documents.infrastructure;

import com.atlas.core.documents.application.FileContent;
import com.atlas.core.documents.application.FileStore;
import com.atlas.core.documents.application.UnreadableFileException;
import java.io.IOException;
import org.springframework.stereotype.Component;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.core.sync.RequestBody;
import software.amazon.awssdk.services.s3.S3Client;

/** Stores document files in the configured bucket through the S3 API. */
@Component
class S3FileStore implements FileStore {

    private final S3Client s3;
    private final String bucket;

    S3FileStore(S3Client s3, StorageProperties properties) {
        this.s3 = s3;
        this.bucket = properties.bucket();
    }

    @Override
    public void put(String key, String contentType, long sizeBytes, FileContent content) {
        try (var in = content.open()) {
            s3.putObject(
                    request -> request.bucket(bucket).key(key).contentType(contentType),
                    RequestBody.fromInputStream(in, sizeBytes));
        } catch (IOException | SdkException e) {
            throw new UnreadableFileException("The file couldn't be stored", e);
        }
    }
}
