package com.atlas.core.shared;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** A secret another service presents in a header, compared in constant time. */
final class SharedSecret {

    private final byte[] expected;

    SharedSecret(String value) {
        this.expected = value.getBytes(StandardCharsets.UTF_8);
    }

    boolean matches(String presented) {
        return presented != null
                && expected.length > 0
                && MessageDigest.isEqual(expected, presented.getBytes(StandardCharsets.UTF_8));
    }
}
