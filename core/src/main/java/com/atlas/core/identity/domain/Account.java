package com.atlas.core.identity.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.UuidGenerator;

/** A person's account. Global: the same account can belong to many tenants through memberships. */
@Entity
@Table(name = "users")
public class Account {

    private static final int MAX_NAME_LENGTH = 100;

    @Id
    @UuidGenerator(style = UuidGenerator.Style.VERSION_7)
    private UUID id;

    private String email;

    @Column(name = "display_name")
    private String displayName;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "password_hash")
    private String passwordHash;

    @Column(name = "last_tenant_id")
    private UUID lastTenantId;

    @SuppressWarnings("FieldCanBeLocal") // mapped column, written by JPA and read in SQL, not in Java
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    protected Account() {}

    private Account(EmailAddress email, String displayName, String passwordHash) {
        this.email = email.value();
        this.displayName = displayName;
        this.passwordHash = passwordHash;
        this.createdAt = Instant.now();
    }

    public static Account register(EmailAddress email, String displayName, String passwordHash) {
        return new Account(email, validName(displayName), passwordHash);
    }

    public void rememberTenant(UUID tenantId) {
        this.lastTenantId = tenantId;
    }

    public UUID id() {
        return id;
    }

    public EmailAddress email() {
        return new EmailAddress(email);
    }

    public String displayName() {
        return displayName;
    }

    public UUID lastTenantId() {
        return lastTenantId;
    }

    private static String validName(String displayName) {
        var name = displayName == null ? "" : displayName.strip();
        if (name.isEmpty() || name.length() > MAX_NAME_LENGTH) {
            throw new IllegalArgumentException("A name is required (at most " + MAX_NAME_LENGTH + " characters)");
        }
        return name;
    }
}
