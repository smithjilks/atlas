package com.atlas.core.shared;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;

class IdsTests {

    @Test
    void idsAreVersionSevenWithTheStandardVariant() {
        var id = Ids.newId();

        assertThat(id.version()).isEqualTo(7);
        assertThat(id.variant()).isEqualTo(2);
    }

    @Test
    void idsCarryTheCurrentTime() {
        long before = System.currentTimeMillis();
        var id = Ids.newId();
        long after = System.currentTimeMillis();

        long millis = id.getMostSignificantBits() >>> 16;
        assertThat(millis).isBetween(before, after);
    }

    @Test
    void idsAreUnique() {
        assertThat(IntStream.range(0, 10_000).mapToObj(i -> Ids.newId())).doesNotHaveDuplicates();
    }
}
