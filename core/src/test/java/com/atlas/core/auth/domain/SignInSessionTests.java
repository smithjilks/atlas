package com.atlas.core.auth.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Duration;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class SignInSessionTests {

    private static final Instant NOW = Instant.parse("2026-12-01T10:00:00Z");

    @Test
    void endsAtItsMaximumAgeHoweverActive() {
        var session = SignInSession.start(UUID.randomUUID(), null, NOW, Duration.ofDays(30));

        assertThat(session.isActive(NOW.plus(Duration.ofDays(30)).minusSeconds(1)))
                .isTrue();
        assertThat(session.isActive(NOW.plus(Duration.ofDays(30)))).isFalse();
    }

    @Test
    void revokingEndsItAndKeepsTheFirstTime() {
        var session = SignInSession.start(UUID.randomUUID(), null, NOW, Duration.ofDays(30));

        session.revoke(NOW.plusSeconds(10));
        session.revoke(NOW.plusSeconds(20));

        assertThat(session.isActive(NOW.plusSeconds(11))).isFalse();
    }

    @Test
    void remembersTheTenantMovedTo() {
        var tenant = UUID.randomUUID();
        var session = SignInSession.start(UUID.randomUUID(), null, NOW, Duration.ofDays(30));

        session.moveTo(tenant);

        assertThat(session.tenantId()).isEqualTo(tenant);
    }

    @Test
    void needsAUserAndAPositiveMaximumAge() {
        assertThatThrownBy(() -> SignInSession.start(null, null, NOW, Duration.ofDays(1)))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> SignInSession.start(UUID.randomUUID(), null, NOW, Duration.ZERO))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
