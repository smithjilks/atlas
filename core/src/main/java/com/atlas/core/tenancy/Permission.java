package com.atlas.core.tenancy;

/**
 * What someone may do inside a tenant. Code checks permissions, never role names, so which role
 * grants what can change in one place ({@link Role}).
 */
public enum Permission {
    /** Ask questions and read answers with citations. */
    ASK,
    /** See the tenant's documents. */
    DOCUMENTS_READ,
    /** Upload, re-index and delete documents. */
    DOCUMENTS_WRITE,
    /** Invite people, change their roles and remove them. */
    MEMBERS_MANAGE,
    /** Rename or delete the tenant. */
    TENANT_MANAGE,
    /** Choose the workspace's AI provider and model, and set its API key. */
    SETTINGS_MANAGE
}
