package com.atlas.core.tenancy.web;

import com.atlas.core.shared.ServiceTokenCheck;
import com.atlas.core.tenancy.Permission;
import java.util.EnumSet;
import java.util.Set;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/**
 * Tells the AI service what the member whose token it forwards may do in their workspace, so it can
 * check an action core doesn't carry out itself (loading the assistant's sample data, say). Needs
 * that member's token and the service token, like the model access it sits beside.
 */
@RestController
class InternalPermissionsController {

    private final ServiceTokenCheck serviceToken;

    InternalPermissionsController(ServiceTokenCheck serviceToken) {
        this.serviceToken = serviceToken;
    }

    @GetMapping("/internal/permissions")
    ResponseEntity<PermissionsResponse> permissions(
            @RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token,
            Authentication authentication) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        var granted = EnumSet.noneOf(Permission.class);
        for (GrantedAuthority authority : authentication.getAuthorities()) {
            for (Permission permission : Permission.values()) {
                if (permission.name().equals(authority.getAuthority())) {
                    granted.add(permission);
                }
            }
        }
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(new PermissionsResponse(granted));
    }

    record PermissionsResponse(Set<Permission> permissions) {}
}
