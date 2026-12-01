package com.atlas.core.auth.application;

/** The refresh token is unknown, expired, reused or from an ended session: the user signs in again. */
public class InvalidRefreshTokenException extends RuntimeException {

    public InvalidRefreshTokenException() {
        super("Your session has ended; sign in again");
    }
}
