package com.atlas.core.identity.domain;

import java.nio.charset.StandardCharsets;

/**
 * Password rules, following NIST SP 800-63B: length matters, composition rules don't. The upper
 * bound comes from bcrypt, which only reads the first 72 bytes.
 */
public final class PasswordPolicy {

    public static final int MIN_LENGTH = 8;
    private static final int MAX_BYTES = 72;

    private PasswordPolicy() {}

    public static void check(String rawPassword) {
        if (rawPassword == null || rawPassword.codePointCount(0, rawPassword.length()) < MIN_LENGTH) {
            throw new IllegalArgumentException("Passwords need at least " + MIN_LENGTH + " characters");
        }
        if (rawPassword.getBytes(StandardCharsets.UTF_8).length > MAX_BYTES) {
            throw new IllegalArgumentException("Passwords can be at most " + MAX_BYTES + " bytes");
        }
    }
}
