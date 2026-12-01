package com.atlas.core.shared;

import java.security.SecureRandom;
import java.util.UUID;

/**
 * Time-ordered ids (UUID version 7, RFC 9562), for entities whose id must exist before they are
 * saved, e.g. because something is derived from it. Same format as the database's uuidv7().
 */
public final class Ids {

    private static final SecureRandom RANDOM = new SecureRandom();

    private Ids() {}

    public static UUID newId() {
        var random = new byte[10];
        RANDOM.nextBytes(random);
        long millis = System.currentTimeMillis();
        // 48-bit Unix milliseconds, version 7, then 12 random bits.
        long high = (millis << 16) | 0x7000L | ((random[0] & 0x0FL) << 8) | (random[1] & 0xFFL);
        // Variant 10, then 62 random bits.
        long low = 0x8000_0000_0000_0000L | ((random[2] & 0x3FL) << 56);
        for (int i = 3; i < 10; i++) {
            low |= (random[i] & 0xFFL) << (8 * (9 - i));
        }
        return new UUID(high, low);
    }
}
