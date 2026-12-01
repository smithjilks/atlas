package com.atlas.core.tenancy.web;

import com.atlas.core.shared.Sessions;
import com.atlas.core.tenancy.Memberships;
import com.atlas.core.tenancy.Permission;
import com.atlas.core.tenancy.TenantMembership;
import com.atlas.core.tenancy.application.TenantService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** The signed-in user's tenants. Any signed-in user may create one and becomes its admin. */
@RestController
@RequestMapping("/api/tenants")
class TenantController {

    private final TenantService tenants;
    private final Memberships memberships;

    TenantController(TenantService tenants, Memberships memberships) {
        this.tenants = tenants;
        this.memberships = memberships;
    }

    @GetMapping
    List<TenantResponse> mine() {
        return memberships.forUser(Sessions.require().userId()).stream()
                .map(TenantResponse::of)
                .toList();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    TenantResponse create(@Valid @RequestBody CreateTenantRequest request) {
        return TenantResponse.of(tenants.create(request.name()));
    }

    record CreateTenantRequest(@NotBlank @Size(max = 100) String name) {}

    record TenantResponse(UUID id, String name, String role, Set<Permission> permissions) {
        static TenantResponse of(TenantMembership membership) {
            return new TenantResponse(
                    membership.tenantId(),
                    membership.tenantName(),
                    membership.role().name(),
                    membership.role().permissions());
        }
    }
}
