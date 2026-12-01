package com.atlas.core.shared;

import java.util.Optional;
import java.util.UUID;
import java.util.function.Supplier;

/**
 * The session of the current thread. Requests bind it once they are authenticated; flows that run
 * before sign-in (sign-up, sign-in itself) bind it explicitly once they know the user.
 *
 * <p>A {@link ScopedValue} rather than a ThreadLocal: it can't leak into the next request on a
 * pooled thread, and it is cheap on virtual threads.
 */
public final class Sessions {

    private static final ScopedValue<Session> CURRENT = ScopedValue.newInstance();

    private Sessions() {}

    public static Optional<Session> current() {
        return CURRENT.isBound() ? Optional.of(CURRENT.get()) : Optional.empty();
    }

    /** The current session; fails if the caller isn't signed in. */
    public static Session require() {
        return current().orElseThrow(() -> new IllegalStateException("No signed-in session"));
    }

    /** The current session's tenant; fails if the caller isn't signed in to one. */
    public static UUID requireTenant() {
        return require().tenant().orElseThrow(NoTenantSelectedException::new);
    }

    /** Runs work as the given session. Transactions it starts are scoped to that user and tenant. */
    public static <T> T callAs(Session session, Supplier<T> work) {
        return ScopedValue.where(CURRENT, session).call(work::get);
    }

    /** Like {@link #callAs(Session, Supplier)} for work that may throw a checked exception. */
    public static <T, X extends Throwable> T callChecked(Session session, ScopedValue.CallableOp<T, X> work) throws X {
        return ScopedValue.where(CURRENT, session).call(work);
    }
}
