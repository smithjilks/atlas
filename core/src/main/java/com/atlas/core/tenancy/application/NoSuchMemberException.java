package com.atlas.core.tenancy.application;

/** The user isn't a member of the current tenant (or can't be seen from it). */
public class NoSuchMemberException extends RuntimeException {

    public NoSuchMemberException() {
        super("No such member in this tenant");
    }
}
