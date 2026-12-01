package com.atlas.core.auth.application;

import java.time.Duration;

/**
 * How long sign-ins last.
 *
 * @param idleTimeout a refresh token lapses if unused this long (signed out after a break)
 * @param sessionMaxAge a sign-in ends this long after it started, however active it is
 * @param reuseGrace how long a used refresh token is still accepted, for concurrent requests
 */
public record RefreshSettings(Duration idleTimeout, Duration sessionMaxAge, Duration reuseGrace) {

    public RefreshSettings {
        if (idleTimeout.isNegative() || idleTimeout.isZero() || sessionMaxAge.isNegative() || sessionMaxAge.isZero()) {
            throw new IllegalArgumentException("Refresh token lifetimes must be positive");
        }
        if (reuseGrace.isNegative()) {
            throw new IllegalArgumentException("The reuse grace period can't be negative");
        }
    }
}
