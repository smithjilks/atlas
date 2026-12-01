package com.atlas.core.tenancy.domain;

import java.util.List;
import java.util.UUID;

/** Every tenant keeps at least one admin: nobody can demote, remove or let leave the last one. */
public final class AdminPolicy {

    private AdminPolicy() {}

    /**
     * @param admins the tenant's current admins
     * @param userId the user who is about to stop being an admin (demoted, removed or leaving)
     * @throws LastAdminException if they are the only admin
     */
    public static void requireAnotherAdmin(List<Membership> admins, UUID userId) {
        var others =
                admins.stream().filter(admin -> !admin.userId().equals(userId)).count();
        var isAdmin = admins.stream().anyMatch(admin -> admin.userId().equals(userId));
        if (isAdmin && others == 0) {
            throw new LastAdminException();
        }
    }

    /** The change would leave the tenant without an admin. */
    public static class LastAdminException extends RuntimeException {
        LastAdminException() {
            super("A tenant needs at least one admin; make someone else an admin first");
        }
    }
}
