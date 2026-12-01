package com.atlas.core.tenancy.infrastructure;

import com.atlas.core.shared.Mailer;
import com.atlas.core.tenancy.Role;
import com.atlas.core.tenancy.application.InvitationIssued;
import com.atlas.core.tenancy.application.InvitationTokens;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.modulith.events.ApplicationModuleListener;
import org.springframework.stereotype.Component;
import org.springframework.web.util.UriComponentsBuilder;

/**
 * Sends the invitation email once the invitation is committed. Runs asynchronously; Spring
 * Modulith records the event until this listener succeeds, so a mail outage delays the email
 * instead of losing it.
 */
@Component
class InvitationEmails {

    private static final DateTimeFormatter DATE =
            DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH).withZone(ZoneOffset.UTC);

    private final Mailer mailer;
    private final InvitationTokens tokens;
    private final String webBaseUrl;

    InvitationEmails(Mailer mailer, InvitationTokens tokens, @Value("${atlas.web.base-url}") String webBaseUrl) {
        this.mailer = mailer;
        this.tokens = tokens;
        this.webBaseUrl = webBaseUrl;
    }

    @ApplicationModuleListener
    void send(InvitationIssued invitation) {
        var acceptUrl = UriComponentsBuilder.fromUriString(webBaseUrl)
                .path("/invite")
                .queryParam("token", tokens.tokenFor(invitation.invitationId(), invitation.expiresAt()))
                .build()
                .toUriString();
        mailer.send(new Mailer.Mail(
                invitation.email(),
                invitation.inviterName() + " invited you to join " + invitation.tenantName() + " on Atlas",
                "invitation",
                Map.of(
                        "inviterName", invitation.inviterName(),
                        "tenantName", invitation.tenantName(),
                        "roleLabel", label(invitation.role()),
                        "roleDescription", description(invitation.role()),
                        "acceptUrl", acceptUrl,
                        "expiresOn", DATE.format(invitation.expiresAt()),
                        "recipientEmail", invitation.email())));
    }

    private static String label(Role role) {
        return switch (role) {
            case ADMIN -> "Admin";
            case EDITOR -> "Editor";
            case MEMBER -> "Member";
        };
    }

    private static String description(Role role) {
        return switch (role) {
            case ADMIN -> "manage people and settings, upload documents and ask questions";
            case EDITOR -> "upload and manage documents and ask questions";
            case MEMBER -> "ask questions and read your team's documents";
        };
    }
}
