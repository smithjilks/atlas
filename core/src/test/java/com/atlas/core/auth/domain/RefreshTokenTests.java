package com.atlas.core.auth.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.atlas.core.auth.domain.RefreshToken.Use;
import java.time.Duration;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class RefreshTokenTests {

    private static final Instant NOW = Instant.parse("2026-12-01T10:00:00Z");
    private static final Duration IDLE = Duration.ofDays(7);
    private static final Duration GRACE = Duration.ofSeconds(30);

    private final SignInSession session = SignInSession.start(UUID.randomUUID(), null, NOW, Duration.ofDays(30));

    @Test
    void aFreshTokenIsAcceptedOnce() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);

        assertThat(token.use(session, NOW.plusSeconds(60), GRACE)).isEqualTo(Use.ACCEPTED);
    }

    @Test
    void usingItAgainWithinTheGracePeriodIsAccepted() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);
        token.use(session, NOW, GRACE);

        assertThat(token.use(session, NOW.plusSeconds(29), GRACE)).isEqualTo(Use.ACCEPTED);
    }

    @Test
    void usingItAgainAfterTheGracePeriodIsReuse() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);
        token.use(session, NOW, GRACE);

        assertThat(token.use(session, NOW.plusSeconds(30), GRACE)).isEqualTo(Use.REUSED);
    }

    @Test
    void theGracePeriodCountsFromTheFirstUse() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);
        token.use(session, NOW, GRACE);
        token.use(session, NOW.plusSeconds(20), GRACE);

        assertThat(token.use(session, NOW.plusSeconds(40), GRACE)).isEqualTo(Use.REUSED);
    }

    @Test
    void anUnusedTokenLapsesAfterTheIdleTimeout() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);

        assertThat(token.use(session, NOW.plus(IDLE), GRACE)).isEqualTo(Use.REJECTED);
    }

    @Test
    void aTokenNeverOutlivesItsSession() {
        var late = NOW.plus(Duration.ofDays(28));
        var token = RefreshToken.issue(session, "hash", late, IDLE);

        assertThat(token.expiresAt()).isEqualTo(session.expiresAt());
        assertThat(token.use(session, session.expiresAt(), GRACE)).isEqualTo(Use.REJECTED);
    }

    @Test
    void aRevokedSessionRejectsItsTokens() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);
        session.revoke(NOW.plusSeconds(1));

        assertThat(token.use(session, NOW.plusSeconds(2), GRACE)).isEqualTo(Use.REJECTED);
    }

    @Test
    void aTokenIsOnlyUsableWithItsOwnSession() {
        var token = RefreshToken.issue(session, "hash", NOW, IDLE);
        var other = SignInSession.start(session.userId(), null, NOW, Duration.ofDays(30));

        assertThatThrownBy(() -> token.use(other, NOW, GRACE)).isInstanceOf(IllegalArgumentException.class);
    }
}
