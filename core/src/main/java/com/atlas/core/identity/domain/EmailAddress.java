package com.atlas.core.identity.domain;

import java.util.Locale;
import java.util.regex.Pattern;

/**
 * An email address in its canonical form: trimmed and lower-case, so "Jane@Example.com" and
 * "jane@example.com" are the same account. Validation is deliberately loose (one @, a dot in the
 * domain); the invite and verification emails are the real proof an address works.
 */
public record EmailAddress(String value) {

    private static final Pattern SHAPE = Pattern.compile("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$");
    private static final int MAX_LENGTH = 254;

    public EmailAddress {
        if (value == null
                || value.length() > MAX_LENGTH
                || !SHAPE.matcher(value).matches()) {
            throw new IllegalArgumentException("Not a valid email address");
        }
        if (!value.equals(canonical(value))) {
            throw new IllegalArgumentException("Email addresses are stored in canonical form; use EmailAddress.of");
        }
    }

    public static EmailAddress of(String raw) {
        if (raw == null) {
            throw new IllegalArgumentException("Not a valid email address");
        }
        return new EmailAddress(canonical(raw));
    }

    private static String canonical(String raw) {
        return raw.strip().toLowerCase(Locale.ROOT);
    }

    @Override
    public String toString() {
        return value;
    }
}
