package com.atlas.core.auth.application;

/** The user asked for a tenant they don't belong to. */
public class NotAMemberException extends RuntimeException {

    public NotAMemberException() {
        super("You are not a member of this tenant");
    }
}
