package com.atlas.core.tenancy.infrastructure;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalStateException;

import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class HmacInvitationTokensTests {

    private static final String SECRET = "a-test-secret-that-is-long-enough-to-use";
    private static final UUID ID = UUID.fromString("019a0000-0000-7000-8000-000000000001");
    private static final Instant EXPIRY = Instant.parse("2026-12-08T12:00:00Z");

    private final HmacInvitationTokens tokens = new HmacInvitationTokens(SECRET);

    @Test
    void theSameInvitationAlwaysGetsTheSameToken() {
        assertThat(tokens.tokenFor(ID, EXPIRY)).isEqualTo(tokens.tokenFor(ID, EXPIRY));
    }

    @Test
    void aNewExpiryOrAnotherSecretGivesADifferentToken() {
        var token = tokens.tokenFor(ID, EXPIRY);

        assertThat(tokens.tokenFor(ID, EXPIRY.plusSeconds(1))).isNotEqualTo(token);
        assertThat(new HmacInvitationTokens(SECRET + "!").tokenFor(ID, EXPIRY)).isNotEqualTo(token);
    }

    @Test
    void tokensAreUrlSafeAndHashesAreHexSha256() {
        var token = tokens.tokenFor(ID, EXPIRY);

        assertThat(token).matches("[A-Za-z0-9_-]{43}");
        assertThat(tokens.hash(token)).matches("[0-9a-f]{64}").isNotEqualTo(token);
    }

    @Test
    void shortSecretsAreRejected() {
        assertThatIllegalStateException().isThrownBy(() -> new HmacInvitationTokens("too-short"));
    }
}
