package com.atlas.core.auth.application;

import java.util.Optional;
import java.util.UUID;

/** The sign-in session behind the current request's access token. */
public interface CurrentSignIn {

    /** Empty for a token issued before sessions existed, or outside a request. */
    Optional<UUID> sessionId();
}
