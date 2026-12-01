package com.atlas.core.tenancy.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.UuidGenerator;

/** An organisation using Atlas. Its documents, conversations and members are isolated from other tenants. */
@Entity
@Table(name = "tenants")
public class Tenant {

    private static final int MAX_NAME_LENGTH = 100;

    @Id
    @UuidGenerator(style = UuidGenerator.Style.VERSION_7)
    private UUID id;

    private String name;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    protected Tenant() {}

    private Tenant(String name) {
        this.name = name;
        this.createdAt = Instant.now();
    }

    public static Tenant named(String name) {
        return new Tenant(validName(name));
    }

    public void rename(String name) {
        this.name = validName(name);
    }

    public UUID id() {
        return id;
    }

    public String name() {
        return name;
    }

    private static String validName(String name) {
        var trimmed = name == null ? "" : name.strip();
        if (trimmed.isEmpty() || trimmed.length() > MAX_NAME_LENGTH) {
            throw new IllegalArgumentException(
                    "A tenant name is required (at most " + MAX_NAME_LENGTH + " characters)");
        }
        return trimmed;
    }
}
