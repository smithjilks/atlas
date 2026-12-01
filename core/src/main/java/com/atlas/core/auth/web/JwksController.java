package com.atlas.core.auth.web;

import com.atlas.core.auth.application.TokenIssuer;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** Publishes the public keys that verify core's tokens (RFC 7517). The gateway fetches and caches them. */
@RestController
class JwksController {

    private final TokenIssuer tokens;

    JwksController(TokenIssuer tokens) {
        this.tokens = tokens;
    }

    @GetMapping("/.well-known/jwks.json")
    Map<String, Object> keys() {
        return tokens.publicKeys();
    }
}
