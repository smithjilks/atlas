package com.atlas.core.ai.infrastructure;

import com.atlas.core.ai.application.SecretCipher;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.UUID;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * AES-256-GCM with a key derived from {@code atlas.secrets.key}. The tenant id is authenticated
 * data, so a ciphertext only decrypts for the tenant it was written for. Layout: a version byte,
 * the 12-byte nonce, then the ciphertext and tag.
 */
@Component
class AesGcmSecretCipher implements SecretCipher {

    private static final Logger log = LoggerFactory.getLogger(AesGcmSecretCipher.class);
    private static final String DEVELOPMENT_KEY = "dev-only-secrets-key-change-me-before-sharing";
    private static final int MIN_KEY_LENGTH = 32;
    private static final byte VERSION = 1;
    private static final int NONCE_BYTES = 12;
    private static final int TAG_BITS = 128;

    private final SecretKeySpec key;
    private final SecureRandom random = new SecureRandom();

    AesGcmSecretCipher(@Value("${atlas.secrets.key}") String secret) {
        if (secret == null || secret.length() < MIN_KEY_LENGTH) {
            throw new IllegalStateException("atlas.secrets.key must be at least " + MIN_KEY_LENGTH + " characters");
        }
        if (DEVELOPMENT_KEY.equals(secret)) {
            log.warn(
                    "Workspace secrets are encrypted with the development key; set ATLAS_SECRETS_KEY outside development.");
        }
        this.key = new SecretKeySpec(derive(secret), "AES");
    }

    private static byte[] derive(String secret) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            digest.update("atlas-secrets-v1:".getBytes(StandardCharsets.UTF_8));
            return digest.digest(secret.getBytes(StandardCharsets.UTF_8));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public byte[] encrypt(UUID tenantId, String plaintext) {
        var nonce = new byte[NONCE_BYTES];
        random.nextBytes(nonce);
        try {
            var cipher = cipher(Cipher.ENCRYPT_MODE, nonce, tenantId);
            var sealed = cipher.doFinal(plaintext.getBytes(StandardCharsets.UTF_8));
            return ByteBuffer.allocate(1 + NONCE_BYTES + sealed.length)
                    .put(VERSION)
                    .put(nonce)
                    .put(sealed)
                    .array();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("Couldn't encrypt the secret", e);
        }
    }

    @Override
    public String decrypt(UUID tenantId, byte[] ciphertext) {
        if (ciphertext.length <= 1 + NONCE_BYTES || ciphertext[0] != VERSION) {
            throw new IllegalStateException("Unrecognised secret format");
        }
        var nonce = new byte[NONCE_BYTES];
        System.arraycopy(ciphertext, 1, nonce, 0, NONCE_BYTES);
        try {
            var cipher = cipher(Cipher.DECRYPT_MODE, nonce, tenantId);
            var plain = cipher.doFinal(ciphertext, 1 + NONCE_BYTES, ciphertext.length - 1 - NONCE_BYTES);
            return new String(plain, StandardCharsets.UTF_8);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("Couldn't decrypt the secret; was ATLAS_SECRETS_KEY changed?", e);
        }
    }

    private Cipher cipher(int mode, byte[] nonce, UUID tenantId) throws GeneralSecurityException {
        var cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(mode, key, new GCMParameterSpec(TAG_BITS, nonce));
        cipher.updateAAD(ByteBuffer.allocate(16)
                .putLong(tenantId.getMostSignificantBits())
                .putLong(tenantId.getLeastSignificantBits())
                .array());
        return cipher;
    }
}
