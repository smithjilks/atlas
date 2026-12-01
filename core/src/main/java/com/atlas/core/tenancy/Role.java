package com.atlas.core.tenancy;

import static com.atlas.core.tenancy.Permission.ASK;
import static com.atlas.core.tenancy.Permission.DOCUMENTS_READ;
import static com.atlas.core.tenancy.Permission.DOCUMENTS_WRITE;

import java.util.Collections;
import java.util.EnumSet;
import java.util.Set;

/** A member's role in one tenant. The same person can hold different roles in different tenants. */
public enum Role {
    /** Manages people and settings, plus everything an editor can do. */
    ADMIN(EnumSet.allOf(Permission.class)),
    /** Curates the knowledge base: uploads and manages documents. */
    EDITOR(EnumSet.of(ASK, DOCUMENTS_READ, DOCUMENTS_WRITE)),
    /** Asks questions and reads documents. */
    MEMBER(EnumSet.of(ASK, DOCUMENTS_READ));

    private final Set<Permission> permissions;

    Role(Set<Permission> permissions) {
        this.permissions = Collections.unmodifiableSet(permissions);
    }

    public Set<Permission> permissions() {
        return permissions;
    }

    public boolean allows(Permission permission) {
        return permissions.contains(permission);
    }
}
