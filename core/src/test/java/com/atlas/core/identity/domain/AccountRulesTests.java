package com.atlas.core.identity.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class AccountRulesTests {

    @Test
    void emailsAreCanonicalised() {
        assertThat(EmailAddress.of("  Jane.Doe@Example.COM ").value()).isEqualTo("jane.doe@example.com");
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "jane", "jane@", "@example.com", "jane@example", "ja ne@example.com"})
    void malformedEmailsAreRejected(String email) {
        assertThatThrownBy(() -> EmailAddress.of(email)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void passwordsNeedEightCharacters() {
        assertThatThrownBy(() -> PasswordPolicy.check("seven77")).isInstanceOf(IllegalArgumentException.class);
        PasswordPolicy.check("eight888");
    }

    @Test
    void passwordsLongerThanBcryptReadsAreRejected() {
        assertThatThrownBy(() -> PasswordPolicy.check("x".repeat(73))).isInstanceOf(IllegalArgumentException.class);
        PasswordPolicy.check("x".repeat(72));
    }

    @Test
    void accountsNeedAName() {
        var email = EmailAddress.of("jane@example.com");
        assertThatThrownBy(() -> Account.register(email, "   ", "hash")).isInstanceOf(IllegalArgumentException.class);
        assertThat(Account.register(email, "  Jane  ", "hash").displayName()).isEqualTo("Jane");
    }
}
