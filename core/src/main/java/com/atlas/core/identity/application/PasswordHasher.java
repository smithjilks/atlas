package com.atlas.core.identity.application;

/** Hashes and checks passwords. The adapter picks the algorithm; hashes say which one made them. */
public interface PasswordHasher {

    String hash(String rawPassword);

    boolean matches(String rawPassword, String hash);
}
