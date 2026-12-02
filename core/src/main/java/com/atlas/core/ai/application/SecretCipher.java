package com.atlas.core.ai.application;

import java.util.UUID;

/**
 * Encrypts workspace secrets at rest. Each ciphertext is bound to its tenant, so a value copied
 * into another tenant's row can't be decrypted there.
 */
public interface SecretCipher {

    byte[] encrypt(UUID tenantId, String plaintext);

    String decrypt(UUID tenantId, byte[] ciphertext);
}
