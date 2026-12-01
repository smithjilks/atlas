package com.atlas.core.shared;

/** The request needs a current tenant, but the token isn't scoped to one yet. */
public class NoTenantSelectedException extends RuntimeException {

    public NoTenantSelectedException() {
        super("Choose a tenant first: create one or switch to one you belong to");
    }
}
