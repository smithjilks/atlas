package com.atlas.gateway.filter;

import java.util.Optional;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.security.core.context.ReactiveSecurityContextHolder;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

/**
 * Tells downstream services who is calling: the verified user and tenant from the token, as
 * X-User-Id and X-Tenant-Id. Any copies the client sent are removed first, so the headers can
 * only come from a verified token. Services that can verify the token themselves (core) still do.
 */
@Component
class IdentityHeadersFilter implements GlobalFilter, Ordered {

    static final String USER_HEADER = "X-User-Id";
    static final String TENANT_HEADER = "X-Tenant-Id";
    private static final String TENANT_CLAIM = "tid";

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        return ReactiveSecurityContextHolder.getContext()
                .map(SecurityContext::getAuthentication)
                .filter(JwtAuthenticationToken.class::isInstance)
                .map(authentication -> Optional.of(((JwtAuthenticationToken) authentication).getToken()))
                .defaultIfEmpty(Optional.empty())
                .flatMap(token -> chain.filter(withIdentityHeaders(exchange, token)));
    }

    private static ServerWebExchange withIdentityHeaders(ServerWebExchange exchange, Optional<Jwt> token) {
        var request = exchange.getRequest().mutate().headers(headers -> {
            headers.remove(USER_HEADER);
            headers.remove(TENANT_HEADER);
            token.ifPresent(jwt -> {
                headers.set(USER_HEADER, jwt.getSubject());
                Optional.ofNullable(jwt.getClaimAsString(TENANT_CLAIM))
                        .ifPresent(tenant -> headers.set(TENANT_HEADER, tenant));
            });
        });
        return exchange.mutate().request(request.build()).build();
    }

    @Override
    public int getOrder() {
        return Ordered.HIGHEST_PRECEDENCE;
    }
}
