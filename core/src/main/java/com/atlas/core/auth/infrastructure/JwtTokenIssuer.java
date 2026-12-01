package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.application.TokenIssuer;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.source.ImmutableJWKSet;
import java.time.Clock;
import java.util.Map;
import java.util.UUID;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.stereotype.Component;

/**
 * Signs RS256 JWTs: subject = user id, tid = tenant id (absent until the user picks a tenant),
 * sid = sign-in session.
 */
@Component
class JwtTokenIssuer implements TokenIssuer {

    private final JwtEncoder encoder;
    private final RSAKey key;
    private final AuthProperties properties;
    private final Clock clock;

    JwtTokenIssuer(RSAKey signingKey, AuthProperties properties) {
        this.encoder = new NimbusJwtEncoder(new ImmutableJWKSet<>(new JWKSet(signingKey)));
        this.key = signingKey;
        this.properties = properties;
        this.clock = Clock.systemUTC();
    }

    @Override
    public IssuedToken issue(UUID userId, UUID tenantId, UUID sessionId) {
        var now = clock.instant();
        var expiresAt = now.plus(properties.tokenTtl());
        var claims = JwtClaimsSet.builder()
                .issuer(properties.issuer())
                .subject(userId.toString())
                .issuedAt(now)
                .expiresAt(expiresAt)
                .id(UUID.randomUUID().toString());
        if (tenantId != null) {
            claims.claim(TENANT_CLAIM, tenantId.toString());
        }
        if (sessionId != null) {
            claims.claim(SESSION_CLAIM, sessionId.toString());
        }
        var header =
                JwsHeader.with(SignatureAlgorithm.RS256).keyId(key.getKeyID()).build();
        var jwt = encoder.encode(JwtEncoderParameters.from(header, claims.build()));
        return new IssuedToken(jwt.getTokenValue(), expiresAt);
    }

    @Override
    public Map<String, Object> publicKeys() {
        return new JWKSet(key).toPublicJWKSet().toJSONObject();
    }
}
