package com.atlas.core;

import java.net.URI;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.springframework.test.context.DynamicPropertyRegistrar;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import org.testcontainers.utility.MountableFile;
import software.amazon.awssdk.auth.credentials.AwsBasicCredentials;
import software.amazon.awssdk.auth.credentials.StaticCredentialsProvider;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.S3Client;

/**
 * Postgres for integration tests, set up like compose.yaml: the same image and the same init
 * script, so the app connects as the restricted application role while Liquibase connects as the
 * owner. A service connection can't express two sets of credentials, so properties are registered
 * by hand.
 */
@TestConfiguration(proxyBeanMethods = false)
public class TestcontainersConfiguration {

    static final DockerImageName POSTGRES_IMAGE = DockerImageName.parse("postgres:18-alpine");
    static final DockerImageName MAILPIT_IMAGE = DockerImageName.parse("axllent/mailpit:v1.33.1");
    static final DockerImageName OBJECT_STORE_IMAGE = DockerImageName.parse("rustfs/rustfs:1.0.7");
    static final DockerImageName KAFKA_IMAGE = DockerImageName.parse("apache/kafka:4.1.1");
    static final int SMTP_PORT = 1025;
    static final int S3_PORT = 9000;
    public static final String S3_ACCESS_KEY = "atlas-test";
    public static final String S3_SECRET_KEY = "atlas-test-secret";
    public static final String DOCUMENTS_BUCKET = "atlas-documents-test";
    static final int MAILPIT_API_PORT = 8025;
    public static final String APP_USER = "atlas_app";
    public static final String APP_PASSWORD = "atlas-app-test-password";

    /** A Postgres container with the application role created by infra/postgres/init. */
    public static PostgreSQLContainer newPostgres() {
        return new PostgreSQLContainer(POSTGRES_IMAGE)
                .withEnv("POSTGRES_APP_USER", APP_USER)
                .withEnv("POSTGRES_APP_PASSWORD", APP_PASSWORD)
                .withCopyFileToContainer(
                        MountableFile.forHostPath("../infra/postgres/init/10-app-role.sh", 0755),
                        "/docker-entrypoint-initdb.d/10-app-role.sh");
    }

    @Bean
    PostgreSQLContainer postgresContainer() {
        return newPostgres();
    }

    /** Kafka, the compose image, for the events core consumes. */
    @Bean
    @ServiceConnection
    KafkaContainer kafkaContainer() {
        return new KafkaContainer(KAFKA_IMAGE);
    }

    /** Mailpit, as in compose: catches what core sends so tests can read it through its API. */
    @Bean
    GenericContainer<?> mailpitContainer() {
        return new GenericContainer<>(MAILPIT_IMAGE)
                .withExposedPorts(SMTP_PORT, MAILPIT_API_PORT)
                .waitingFor(Wait.forHttp("/readyz").forPort(MAILPIT_API_PORT));
    }

    @Bean
    MailpitInbox mailpitInbox(GenericContainer<?> mailpitContainer) {
        return new MailpitInbox(
                "http://" + mailpitContainer.getHost() + ":" + mailpitContainer.getMappedPort(MAILPIT_API_PORT));
    }

    @Bean
    DynamicPropertyRegistrar mailProperties(GenericContainer<?> mailpitContainer) {
        return registry -> {
            registry.add("spring.mail.host", mailpitContainer::getHost);
            registry.add("spring.mail.port", () -> mailpitContainer.getMappedPort(SMTP_PORT));
        };
    }

    /** RustFS, as in compose, with the documents bucket created up front like compose's init job. */
    @Bean
    GenericContainer<?> objectStoreContainer() {
        return new GenericContainer<>(OBJECT_STORE_IMAGE)
                .withEnv("RUSTFS_ACCESS_KEY", S3_ACCESS_KEY)
                .withEnv("RUSTFS_SECRET_KEY", S3_SECRET_KEY)
                .withEnv("RUSTFS_VOLUMES", "/data")
                .withEnv("RUSTFS_ADDRESS", ":" + S3_PORT)
                .withExposedPorts(S3_PORT)
                .waitingFor(Wait.forHttp("/health").forPort(S3_PORT));
    }

    @Bean(destroyMethod = "close")
    TestBucket testBucket(GenericContainer<?> objectStoreContainer) {
        var s3 = S3Client.builder()
                .endpointOverride(URI.create(
                        "http://" + objectStoreContainer.getHost() + ":" + objectStoreContainer.getMappedPort(S3_PORT)))
                .region(Region.US_EAST_1)
                .credentialsProvider(
                        StaticCredentialsProvider.create(AwsBasicCredentials.create(S3_ACCESS_KEY, S3_SECRET_KEY)))
                .forcePathStyle(true)
                .build();
        s3.createBucket(request -> request.bucket(DOCUMENTS_BUCKET));
        return new TestBucket(s3, DOCUMENTS_BUCKET);
    }

    @Bean
    DynamicPropertyRegistrar storageProperties(GenericContainer<?> objectStoreContainer) {
        return registry -> {
            registry.add(
                    "atlas.storage.endpoint",
                    () -> "http://" + objectStoreContainer.getHost() + ":"
                            + objectStoreContainer.getMappedPort(S3_PORT));
            registry.add("atlas.storage.access-key", () -> S3_ACCESS_KEY);
            registry.add("atlas.storage.secret-key", () -> S3_SECRET_KEY);
            registry.add("atlas.storage.bucket", () -> DOCUMENTS_BUCKET);
        };
    }

    @Bean
    DynamicPropertyRegistrar postgresProperties(PostgreSQLContainer postgres) {
        return registry -> {
            registry.add("spring.datasource.url", postgres::getJdbcUrl);
            registry.add("spring.datasource.username", () -> APP_USER);
            registry.add("spring.datasource.password", () -> APP_PASSWORD);
            registry.add("spring.liquibase.url", postgres::getJdbcUrl);
            registry.add("spring.liquibase.user", postgres::getUsername);
            registry.add("spring.liquibase.password", postgres::getPassword);
            registry.add("spring.liquibase.parameters.app_role", () -> APP_USER);
        };
    }
}
