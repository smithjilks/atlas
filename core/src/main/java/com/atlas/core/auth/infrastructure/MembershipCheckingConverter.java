package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.application.TokenIssuer;
import com.atlas.core.shared.Session;
import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.Memberships;
import com.atlas.core.tenancy.Role;
import java.util.UUID;
import org.springframework.core.convert.converter.Converter;
import org.springframework.security.authentication.AbstractAuthenticationToken;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.InvalidBearerTokenException;
import org.springframework.stereotype.Component;

/**
 * Turns a verified token into a {@link SessionAuthentication}. For a tenant-scoped token it looks
 * the membership up again, so removing someone or changing their role takes effect on their next
 * request instead of when their token expires.
 */
@Component
class MembershipCheckingConverter implements Converter<Jwt, AbstractAuthenticationToken> {

    private final Memberships memberships;

    MembershipCheckingConverter(Memberships memberships) {
        this.memberships = memberships;
    }

    @Override
    public AbstractAuthenticationToken convert(Jwt jwt) {
        var session = new Session(uuid(jwt.getSubject()), uuid(jwt.getClaimAsString(TokenIssuer.TENANT_CLAIM)));
        Role role = session.tenant()
                .map(tenantId -> Sessions.callAs(session, () -> memberships.roleIn(tenantId, session.userId()))
                        .orElseThrow(() -> new InvalidBearerTokenException("No longer a member of this tenant")))
                .orElse(null);
        return new SessionAuthentication(session, role, jwt);
    }

    private static UUID uuid(String value) {
        if (value == null) {
            return null;
        }
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException e) {
            throw new InvalidBearerTokenException("Malformed token");
        }
    }
}
