package com.atlas.core.tenancy.web;

import com.atlas.core.tenancy.Invitations;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.application.InvitationService;
import com.atlas.core.tenancy.domain.Invitation;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * Invitations to the current tenant (admins only, enforced in {@link InvitationService}), and the
 * public lookup an invite link page uses. The token travels in the body, not the URL, so it
 * doesn't end up in access logs.
 */
@RestController
@RequestMapping("/api/invitations")
class InvitationController {

    private final InvitationService invitations;

    InvitationController(InvitationService invitations) {
        this.invitations = invitations;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    InvitationResponse invite(@Valid @RequestBody InviteRequest request) {
        return InvitationResponse.of(invitations.invite(request.email(), request.role()));
    }

    @GetMapping
    List<InvitationResponse> pending() {
        return invitations.pending().stream().map(InvitationResponse::of).toList();
    }

    @PostMapping("/{id}/resend")
    InvitationResponse resend(@PathVariable UUID id) {
        return InvitationResponse.of(invitations.resend(id));
    }

    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void cancel(@PathVariable UUID id) {
        invitations.cancel(id);
    }

    /** What an invite link offers. Open to anyone holding the link. */
    @PostMapping("/lookup")
    Invitations.InvitationPreview lookup(@Valid @RequestBody TokenRequest request) {
        return invitations.preview(request.token());
    }

    record InviteRequest(
            @NotBlank @Email @Size(max = 254) String email,
            @NotNull Role role) {}

    record TokenRequest(@NotBlank String token) {}

    record InvitationResponse(UUID id, String email, Role role, Instant createdAt, Instant expiresAt) {
        static InvitationResponse of(Invitation invitation) {
            return new InvitationResponse(
                    invitation.id(),
                    invitation.email(),
                    invitation.role(),
                    invitation.createdAt(),
                    invitation.expiresAt());
        }
    }
}
