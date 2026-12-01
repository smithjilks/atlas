package com.atlas.gateway.filter;

import java.util.function.Consumer;
import org.jspecify.annotations.NullMarked;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.http.HttpHeaders;
import org.springframework.security.core.context.ReactiveSecurityContextHolder;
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
@NullMarked
class IdentityHeadersFilter implements GlobalFilter, Ordered {

    static final String USER_HEADER = "X-User-Id";
    static final String TENANT_HEADER = "X-Tenant-Id";
    private static final String TENANT_CLAIM = "tid";

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        var anonymous = withoutIdentityHeaders(exchange);
        return ReactiveSecurityContextHolder.getContext()
                .flatMap(context -> Mono.justOrEmpty(context.getAuthentication()))
                .ofType(JwtAuthenticationToken.class)
                .map(authentication -> withIdentityHeaders(anonymous, authentication.getToken()))
                .defaultIfEmpty(anonymous)
                .flatMap(chain::filter);
    }

    private static ServerWebExchange withoutIdentityHeaders(ServerWebExchange exchange) {
        return mutateHeaders(exchange, headers -> {
            headers.remove(USER_HEADER);
            headers.remove(TENANT_HEADER);
        });
    }

    private static ServerWebExchange withIdentityHeaders(ServerWebExchange exchange, Jwt token) {
        return mutateHeaders(exchange, headers -> {
            headers.set(USER_HEADER, token.getSubject());
            var tenant = token.getClaimAsString(TENANT_CLAIM);
            if (tenant != null) {
                headers.set(TENANT_HEADER, tenant);
            }
        });
    }

    private static ServerWebExchange mutateHeaders(ServerWebExchange exchange, Consumer<HttpHeaders> change) {
        var request = exchange.getRequest().mutate().headers(change).build();
        return exchange.mutate().request(request).build();
    }

    @Override
    public int getOrder() {
        return Ordered.HIGHEST_PRECEDENCE;
    }
}
