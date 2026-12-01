package com.atlas.core.tenancy;

/** An invite link can't be used. The reason decides the HTTP status. */
public class InvitationException extends RuntimeException {

    public enum Reason {
        NOT_FOUND,
        EXPIRED,
        ALREADY_ACCEPTED,
        WRONG_ACCOUNT,
        ALREADY_INVITED
    }

    private final Reason reason;

    public InvitationException(Reason reason, String message) {
        super(message);
        this.reason = reason;
    }

    public Reason reason() {
        return reason;
    }
}
