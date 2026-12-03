package com.atlas.gateway.config;

import java.security.Principal;
import org.jspecify.annotations.NullMarked;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.gateway.filter.ratelimit.KeyResolver;
import org.springframework.cloud.gateway.filter.ratelimit.RedisRateLimiter;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import reactor.core.publisher.Mono;

/**
 * Two limits on questions, both token buckets in Redis: per user, so one person can't crowd out
 * their colleagues, and per workspace, so one busy workspace can't use up the capacity (and model
 * spend) every workspace shares. Over either, 429.
 */
@Configuration(proxyBeanMethods = false)
@NullMarked
class RateLimitConfiguration {

    private static final String TENANT_CLAIM = "tid";

    /** Limits are per signed-in user (the token's subject), so one user can't use up everyone's. */
    @Bean
    @Primary
    KeyResolver userKeyResolver() {
        return exchange -> exchange.getPrincipal().map(Principal::getName).map(user -> "user:" + user);
    }

    /** The caller's workspace (the token's tenant); a token without one counts as its own user. */
    @Bean
    KeyResolver tenantKeyResolver() {
        return exchange -> exchange.getPrincipal()
                .ofType(JwtAuthenticationToken.class)
                .flatMap(auth -> {
                    var tenant = auth.getToken().getClaimAsString(TENANT_CLAIM);
                    return Mono.just(tenant != null ? "tenant:" + tenant : "user:" + auth.getName());
                });
    }

    @Bean
    @Primary
    RedisRateLimiter userRateLimiter(
            @Value("${ATLAS_QUERY_RATE_PER_SECOND:1}") int rate, @Value("${ATLAS_QUERY_BURST:20}") int burst) {
        return new RedisRateLimiter(rate, burst, 1);
    }

    @Bean
    RedisRateLimiter tenantRateLimiter(
            @Value("${ATLAS_WORKSPACE_QUERY_RATE_PER_SECOND:5}") int rate,
            @Value("${ATLAS_WORKSPACE_QUERY_BURST:100}") int burst) {
        return new RedisRateLimiter(rate, burst, 1);
    }
}
