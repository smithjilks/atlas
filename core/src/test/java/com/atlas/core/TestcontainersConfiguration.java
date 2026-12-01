package com.atlas.core;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.test.context.DynamicPropertyRegistrar;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import org.testcontainers.utility.MountableFile;

/**
 * Postgres for integration tests, set up like compose.yaml: the same image and the same init
 * script, so the app connects as the restricted application role while Liquibase connects as the
 * owner. A service connection can't express two sets of credentials, so properties are registered
 * by hand.
 */
@TestConfiguration(proxyBeanMethods = false)
public class TestcontainersConfiguration {

    static final DockerImageName POSTGRES_IMAGE = DockerImageName.parse("postgres:18-alpine");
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
