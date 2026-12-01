package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.application.TokenIssuer;
import com.atlas.core.shared.Session;
import com.atlas.core.tenancy.Role;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.jspecify.annotations.NullMarked;
import org.jspecify.annotations.Nullable;
import org.springframework.security.authentication.AbstractAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.jwt.Jwt;

/**
 * An authenticated request: the token's session plus the permissions of the user's current role.
 * Authorities are permission names (e.g. MEMBERS_MANAGE), so endpoints check permissions, not roles.
 */
@NullMarked
class SessionAuthentication extends AbstractAuthenticationToken {

    private final Session session;
    private final Jwt token;

    SessionAuthentication(Session session, @Nullable Role role, Jwt token) {
        super(
                role == null
                        ? List.of()
                        : role.permissions().stream()
                                .map(permission -> new SimpleGrantedAuthority(permission.name()))
                                .toList());
        this.session = session;
        this.token = token;
        setAuthenticated(true);
    }

    Session session() {
        return session;
    }

    /** The sign-in session the token was issued for; empty for tokens without one. */
    Optional<UUID> signInSessionId() {
        try {
            return Optional.ofNullable(token.getClaimAsString(TokenIssuer.SESSION_CLAIM))
                    .map(UUID::fromString);
        } catch (IllegalArgumentException e) {
            return Optional.empty();
        }
    }

    @Override
    public Object getPrincipal() {
        return session;
    }

    @Override
    public Object getCredentials() {
        return token;
    }

    @Override
    public String getName() {
        return session.userId().toString();
    }
}
