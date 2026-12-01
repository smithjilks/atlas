package com.atlas.core.identity.infrastructure;

import com.atlas.core.identity.application.PasswordHasher;
import org.springframework.security.crypto.factory.PasswordEncoderFactories;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

/**
 * Spring Security's delegating encoder: bcrypt today, and every hash is prefixed with its
 * algorithm ({bcrypt}...), so the default can move to a stronger one without breaking old hashes.
 */
@Component
class SpringPasswordHasher implements PasswordHasher {

    private final PasswordEncoder encoder = PasswordEncoderFactories.createDelegatingPasswordEncoder();

    @Override
    public String hash(String rawPassword) {
        return encoder.encode(rawPassword);
    }

    @Override
    public boolean matches(String rawPassword, String hash) {
        return encoder.matches(rawPassword, hash);
    }
}
