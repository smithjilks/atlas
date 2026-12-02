package com.atlas.gateway.config;

import java.security.Principal;
import org.jspecify.annotations.NullMarked;
import org.springframework.cloud.gateway.filter.ratelimit.KeyResolver;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration(proxyBeanMethods = false)
@NullMarked
class RateLimitConfiguration {

    /** Limits are per signed-in user (the token's subject), so one user can't use up everyone's. */
    @Bean
    KeyResolver userKeyResolver() {
        return exchange -> exchange.getPrincipal().map(Principal::getName);
    }
}
