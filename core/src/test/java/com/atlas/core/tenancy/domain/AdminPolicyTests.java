package com.atlas.core.tenancy.domain;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.atlas.core.tenancy.Role;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class AdminPolicyTests {

    private final UUID tenant = UUID.randomUUID();
    private final Membership alice = Membership.of(tenant, UUID.randomUUID(), Role.ADMIN);
    private final Membership bob = Membership.of(tenant, UUID.randomUUID(), Role.ADMIN);

    @Test
    void theOnlyAdminCannotStepAside() {
        assertThatThrownBy(() -> AdminPolicy.requireAnotherAdmin(List.of(alice), alice.userId()))
                .isInstanceOf(AdminPolicy.LastAdminException.class);
    }

    @Test
    void anAdminCanStepAsideWhenAnotherRemains() {
        assertThatCode(() -> AdminPolicy.requireAnotherAdmin(List.of(alice, bob), alice.userId()))
                .doesNotThrowAnyException();
    }

    @Test
    void nonAdminsAreNeverBlocked() {
        assertThatCode(() -> AdminPolicy.requireAnotherAdmin(List.of(alice), UUID.randomUUID()))
                .doesNotThrowAnyException();
    }
}
