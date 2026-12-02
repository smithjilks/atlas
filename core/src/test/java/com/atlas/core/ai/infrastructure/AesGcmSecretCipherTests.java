package com.atlas.core.ai.infrastructure;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.UUID;
import org.junit.jupiter.api.Test;

class AesGcmSecretCipherTests {

    private final AesGcmSecretCipher cipher = new AesGcmSecretCipher("a-test-key-that-is-at-least-32-characters");
    private final UUID tenant = UUID.randomUUID();

    @Test
    void decryptsWhatItEncryptedForTheSameTenant() {
        var sealed = cipher.encrypt(tenant, "sk-ant-secret");

        assertThat(cipher.decrypt(tenant, sealed)).isEqualTo("sk-ant-secret");
    }

    @Test
    void encryptingTwiceGivesDifferentCiphertexts() {
        assertThat(cipher.encrypt(tenant, "same")).isNotEqualTo(cipher.encrypt(tenant, "same"));
    }

    @Test
    void aCiphertextDoesNotDecryptForAnotherTenant() {
        var sealed = cipher.encrypt(tenant, "sk-ant-secret");

        assertThatThrownBy(() -> cipher.decrypt(UUID.randomUUID(), sealed)).isInstanceOf(IllegalStateException.class);
    }

    @Test
    void aCiphertextDoesNotDecryptWithAnotherKey() {
        var sealed = cipher.encrypt(tenant, "sk-ant-secret");
        var other = new AesGcmSecretCipher("another-test-key-that-is-at-least-32-chars");

        assertThatThrownBy(() -> other.decrypt(tenant, sealed)).isInstanceOf(IllegalStateException.class);
    }

    @Test
    void tamperingIsDetected() {
        var sealed = cipher.encrypt(tenant, "sk-ant-secret");
        sealed[sealed.length - 1] ^= 1;

        assertThatThrownBy(() -> cipher.decrypt(tenant, sealed)).isInstanceOf(IllegalStateException.class);
    }

    @Test
    void rejectsAShortKey() {
        assertThatThrownBy(() -> new AesGcmSecretCipher("short")).isInstanceOf(IllegalStateException.class);
    }
}
