package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.application.CurrentSignIn;
import java.util.Optional;
import java.util.UUID;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;

/** Reads the sign-in session from the authenticated request's access token. */
@Component
class SecurityContextSignIn implements CurrentSignIn {

    @Override
    public Optional<UUID> sessionId() {
        return SecurityContextHolder.getContext().getAuthentication() instanceof SessionAuthentication authentication
                ? authentication.signInSessionId()
                : Optional.empty();
    }
}
