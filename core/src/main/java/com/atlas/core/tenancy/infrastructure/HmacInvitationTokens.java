package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.tenancy.application.InvitationTokens;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.Base64;
import java.util.HexFormat;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/** token = base64url(HMAC-SHA256(secret, id:expiry)); stored hash = hex(SHA-256(token)). */
@Component
class HmacInvitationTokens implements InvitationTokens {

    private static final Logger log = LoggerFactory.getLogger(HmacInvitationTokens.class);
    private static final String DEVELOPMENT_SECRET = "dev-only-invitation-secret-change-me";
    private static final int MIN_SECRET_LENGTH = 32;

    private final SecretKeySpec key;

    HmacInvitationTokens(@Value("${atlas.invitations.secret}") String secret) {
        if (secret == null || secret.length() < MIN_SECRET_LENGTH) {
            throw new IllegalStateException(
                    "atlas.invitations.secret must be at least " + MIN_SECRET_LENGTH + " characters");
        }
        if (DEVELOPMENT_SECRET.equals(secret)) {
            log.warn(
                    "Invite links are signed with the development secret; set ATLAS_INVITATIONS_SECRET outside development.");
        }
        this.key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
    }

    @Override
    public String tokenFor(UUID invitationId, Instant expiresAt) {
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(key);
            var input = invitationId + ":" + expiresAt.getEpochSecond();
            return Base64.getUrlEncoder()
                    .withoutPadding()
                    .encodeToString(mac.doFinal(input.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("HMAC-SHA256 unavailable", e);
        }
    }

    @Override
    public String hash(String token) {
        try {
            var digest = MessageDigest.getInstance("SHA-256").digest(token.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }
}
