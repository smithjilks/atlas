package com.atlas.core.auth.application;

/** Sign-in failed. Deliberately doesn't say whether the email or the password was wrong. */
public class InvalidCredentialsException extends RuntimeException {

    public InvalidCredentialsException() {
        super("Email or password is incorrect");
    }
}
