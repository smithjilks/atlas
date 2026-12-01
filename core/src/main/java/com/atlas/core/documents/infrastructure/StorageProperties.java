package com.atlas.core.documents.infrastructure;

import java.net.URI;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Where document files are stored: any S3-compatible service.
 *
 * @param endpoint the S3 API endpoint; unset to use AWS's own for the region
 * @param pathStyle address buckets as a path (endpoint/bucket/key) rather than a host name, as
 *     self-hosted stores usually need
 */
@ConfigurationProperties("atlas.storage")
record StorageProperties(
        URI endpoint, String region, String accessKey, String secretKey, String bucket, boolean pathStyle) {}
