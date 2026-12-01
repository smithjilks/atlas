package com.atlas.core.tenancy.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;
import static org.assertj.core.api.Assertions.assertThatIllegalStateException;

import com.atlas.core.tenancy.Role;
import java.time.Duration;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class InvitationTests {

    private static final Instant NOW = Instant.parse("2026-12-01T10:15:30.123456Z");
    private static final Duration WEEK = Duration.ofDays(7);

    @Test
    void anInvitationHasAnIdAndACanonicalEmailFromTheStart() {
        var invitation = pending(" Someone@Example.COM ");

        assertThat(invitation.id()).isNotNull();
        assertThat(invitation.email()).isEqualTo("someone@example.com");
    }

    @Test
    void expiryIsKeptToWholeSeconds() {
        assertThat(pending("a@example.com").expiresAt()).isEqualTo(Instant.parse("2026-12-08T10:15:30Z"));
    }

    @Test
    void anInvitationCanBeAcceptedOnceBeforeItExpires() {
        var invitation = pending("a@example.com");

        invitation.accept(NOW.plus(Duration.ofDays(1)));

        assertThat(invitation.isAccepted()).isTrue();
        assertThatIllegalStateException().isThrownBy(() -> invitation.accept(NOW.plus(Duration.ofDays(2))));
        assertThatIllegalStateException().isThrownBy(() -> invitation.renew(NOW.plus(WEEK)));
    }

    @Test
    void anExpiredInvitationCannotBeAccepted() {
        var invitation = pending("a@example.com");

        assertThat(invitation.isExpired(NOW.plus(WEEK))).isTrue();
        assertThatIllegalStateException().isThrownBy(() -> invitation.accept(NOW.plus(WEEK)));
    }

    @Test
    void renewingAlwaysMovesTheExpiryForward() {
        var invitation = pending("a@example.com");
        var first = invitation.expiresAt();

        invitation.renew(NOW.plus(WEEK));

        assertThat(invitation.expiresAt()).isAfter(first);
    }

    @Test
    void invalidAddressesAreRejected() {
        assertThatIllegalArgumentException().isThrownBy(() -> pending("not-an-email"));
        assertThatIllegalArgumentException().isThrownBy(() -> pending("two@@example.com"));
    }

    private static Invitation pending(String email) {
        return Invitation.pending(UUID.randomUUID(), email, Role.MEMBER, UUID.randomUUID(), NOW, NOW.plus(WEEK));
    }
}
