package com.atlas.core.identity;

import java.util.UUID;

/** An account as other modules see it: no credentials. */
public record AccountView(UUID id, String email, String displayName) {}
