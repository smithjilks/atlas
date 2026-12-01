package com.atlas.core.auth.web;

import com.atlas.core.auth.application.SessionService;
import com.atlas.core.auth.application.SignedInSession;
import com.atlas.core.tenancy.Permission;
import com.atlas.core.tenancy.TenantMembership;
import com.fasterxml.jackson.annotation.JsonInclude;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.time.Instant;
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

@RestController
@RequestMapping("/api/auth")
class AuthController {

    private final SessionService sessions;

    AuthController(SessionService sessions) {
        this.sessions = sessions;
    }

    @PostMapping("/sign-up")
    @ResponseStatus(HttpStatus.CREATED)
    SessionResponse signUp(@Valid @RequestBody SignUpRequest request) {
        if (request.invitationToken() != null) {
            return SessionResponse.of(sessions.signUpWithInvitation(
                    request.email(), request.displayName(), request.password(), request.invitationToken()));
        }
        return SessionResponse.of(sessions.signUp(request.email(), request.displayName(), request.password()));
    }

    /** Accepts an invite link as the signed-in user; the new token is scoped to the tenant joined. */
    @PostMapping("/accept-invitation")
    SessionResponse acceptInvitation(@Valid @RequestBody AcceptInvitationRequest request) {
        return SessionResponse.of(sessions.acceptInvitation(request.token()));
    }

    @PostMapping("/sign-in")
    SessionResponse signIn(@Valid @RequestBody SignInRequest request) {
        return SessionResponse.of(sessions.signIn(request.email(), request.password()));
    }

    /** Swaps a refresh token for the next one and a new access token. Each refresh token works once. */
    @PostMapping("/refresh")
    SessionResponse refresh(@Valid @RequestBody RefreshRequest request) {
        return SessionResponse.of(sessions.refresh(request.refreshToken()));
    }

    /** Ends the sign-in session; its refresh tokens stop working. Succeeds for unknown tokens too. */
    @PostMapping("/sign-out")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void signOut(@Valid @RequestBody RefreshRequest request) {
        sessions.signOut(request.refreshToken());
    }

    /** Exchanges the current token for one scoped to another tenant the user belongs to. */
    @PostMapping("/switch-tenant")
    SessionResponse switchTenant(@Valid @RequestBody SwitchTenantRequest request) {
        return SessionResponse.of(sessions.switchTenant(request.tenantId()));
    }

    @GetMapping("/session")
    SessionResponse session() {
        return SessionResponse.of(sessions.describe());
    }

    record SignUpRequest(
            @NotBlank @Email @Size(max = 254) String email,
            @NotBlank @Size(max = 100) String displayName,
            @NotBlank String password,
            String invitationToken) {}

    record AcceptInvitationRequest(@NotBlank String token) {}

    record SignInRequest(@NotBlank String email, @NotBlank String password) {}

    record SwitchTenantRequest(@NotNull UUID tenantId) {}

    record RefreshRequest(@NotBlank @Size(max = 200) String refreshToken) {}

    @JsonInclude(JsonInclude.Include.NON_NULL)
    record SessionResponse(
            String accessToken,
            String tokenType,
            Instant expiresAt,
            String refreshToken,
            Instant refreshTokenExpiresAt,
            UserResponse user,
            TenantResponse tenant,
            List<TenantResponse> tenants) {

        static SessionResponse of(SignedInSession session) {
            var token = session.token();
            var refresh = session.refresh();
            return new SessionResponse(
                    token == null ? null : token.value(),
                    token == null ? null : "Bearer",
                    token == null ? null : token.expiresAt(),
                    refresh == null ? null : refresh.token(),
                    refresh == null ? null : refresh.expiresAt(),
                    new UserResponse(
                            session.user().id(),
                            session.user().email(),
                            session.user().displayName()),
                    session.tenant().map(TenantResponse::of).orElse(null),
                    session.tenants().stream().map(TenantResponse::of).toList());
        }
    }

    record UserResponse(UUID id, String email, String displayName) {}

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
