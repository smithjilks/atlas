package com.atlas.core.tenancy;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.MailpitInbox;
import com.atlas.core.TestcontainersConfiguration;
import com.jayway.jsonpath.JsonPath;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Inviting by email, the email itself (caught by Mailpit), and accepting as a new or existing user. */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class InvitationFlowTests {

    private static final String PASSWORD = "correct horse battery";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    MailpitInbox inbox;

    @Autowired
    PostgreSQLContainer postgres;

    @Test
    void anInviteEmailLinksToTheInvitation() {
        var admin = adminOf("Acme");
        var invitee = uniqueEmail("new");

        var invited = invite(admin, invitee, "EDITOR");

        assertThat(invited).hasStatus(HttpStatus.CREATED);
        var email = inbox.awaitMessage(invitee);
        assertThat(email.subject()).isEqualTo("Test Admin invited you to join Acme on Atlas");
        assertThat(email.text()).contains("Your role: Editor", "http://localhost:3000/invite?token=");
        assertThat(email.html()).contains("Join Acme on Atlas", "Accept invitation", "#4EA674");

        var preview = lookup(email.inviteToken());
        assertThat(preview).hasStatusOk();
        assertThat(preview).bodyJson().extractingPath("$.tenantName").isEqualTo("Acme");
        assertThat(preview).bodyJson().extractingPath("$.role").isEqualTo("EDITOR");
        assertThat(preview).bodyJson().extractingPath("$.status").isEqualTo("PENDING");
    }

    @Test
    void someoneNewSignsUpFromTheLinkAndLandsInTheTenant() {
        var admin = adminOf("Globex");
        var invitee = uniqueEmail("newcomer");
        invite(admin, invitee, "EDITOR");
        var token = inbox.awaitMessage(invitee).inviteToken();

        var signedUp = signUp(invitee, token);

        assertThat(signedUp).hasStatus(HttpStatus.CREATED);
        assertThat(signedUp).bodyJson().extractingPath("$.tenant.name").isEqualTo("Globex");
        assertThat(signedUp).bodyJson().extractingPath("$.tenant.role").isEqualTo("EDITOR");
        assertThat(lookup(token)).bodyJson().extractingPath("$.status").isEqualTo("ACCEPTED");
        assertThat(signUp(uniqueEmail("late"), token)).hasStatus(HttpStatus.CONFLICT);
    }

    @Test
    void anExistingUserAcceptsWhileSignedIn() {
        var admin = adminOf("Initech");
        var invitee = uniqueEmail("existing");
        var inviteeToken = accessToken(signUp(invitee, null));
        invite(admin, invitee, "MEMBER");

        var accepted = post(
                "/api/auth/accept-invitation",
                inviteeToken,
                "{\"token\": \"%s\"}".formatted(inbox.awaitMessage(invitee).inviteToken()));

        assertThat(accepted).hasStatusOk();
        assertThat(accepted).bodyJson().extractingPath("$.tenant.name").isEqualTo("Initech");
        assertThat(accepted).bodyJson().extractingPath("$.tenant.role").isEqualTo("MEMBER");
        assertThat(accepted)
                .bodyJson()
                .extractingPath("$.tenant.permissions")
                .asArray()
                .containsExactlyInAnyOrder("ASK", "DOCUMENTS_READ");
    }

    @Test
    void aLinkOnlyWorksForTheAddressItWasSentTo() {
        var admin = adminOf("Umbrella");
        var invitee = uniqueEmail("intended");
        invite(admin, invitee, "MEMBER");
        var token = inbox.awaitMessage(invitee).inviteToken();

        var someoneElse = accessToken(signUp(uniqueEmail("other"), null));
        var accepted = post("/api/auth/accept-invitation", someoneElse, "{\"token\": \"%s\"}".formatted(token));
        assertThat(accepted).hasStatus(HttpStatus.FORBIDDEN);

        var signedUp = signUp(uniqueEmail("forwarded"), token);
        assertThat(signedUp).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(lookup(token)).bodyJson().extractingPath("$.status").isEqualTo("PENDING");
    }

    @Test
    void onlyPeopleWhoManageMembersCanInvite() {
        var admin = adminOf("Hooli");
        var member = uniqueEmail("member");
        invite(admin, member, "EDITOR");
        var editorToken = accessToken(signUp(member, inbox.awaitMessage(member).inviteToken()));

        assertThat(invite(editorToken, uniqueEmail("friend"), "MEMBER")).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(get("/api/invitations", editorToken)).hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void resendingRetiresTheOldLink() {
        var admin = adminOf("Stark");
        var invitee = uniqueEmail("slow");
        var id = id(invite(admin, invitee, "MEMBER"));
        var oldToken = inbox.awaitMessage(invitee).inviteToken();

        var resent = post("/api/invitations/%s/resend".formatted(id), admin, "{}");

        assertThat(resent).hasStatusOk();
        var newToken = inbox.awaitMessages(invitee, 2).getFirst().inviteToken();
        assertThat(newToken).isNotEqualTo(oldToken);
        assertThat(lookup(oldToken)).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(lookup(newToken)).hasStatusOk();
    }

    @Test
    void cancellingRemovesTheInvitation() {
        var admin = adminOf("Wayne");
        var invitee = uniqueEmail("cancelled");
        var id = id(invite(admin, invitee, "MEMBER"));
        var token = inbox.awaitMessage(invitee).inviteToken();
        assertThat(get("/api/invitations", admin))
                .bodyJson()
                .extractingPath("$[0].email")
                .isEqualTo(invitee);

        var cancelled = mvc.delete()
                .uri("/api/invitations/%s".formatted(id))
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + admin)
                .exchange();

        assertThat(cancelled).hasStatus(HttpStatus.NO_CONTENT);
        assertThat(lookup(token)).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(get("/api/invitations", admin))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .isEmpty();
    }

    @Test
    void anAddressCanOnlyHaveOnePendingInvitationPerTenant() {
        var admin = adminOf("Cyberdyne");
        var invitee = uniqueEmail("twice");
        invite(admin, invitee, "MEMBER");

        var again = invite(admin, invitee.toUpperCase(), "EDITOR");

        assertThat(again).hasStatus(HttpStatus.CONFLICT);
        assertThat(again).bodyJson().extractingPath("$.reason").isEqualTo("ALREADY_INVITED");
    }

    @Test
    void adminsCannotTouchAnotherTenantsInvitations() {
        var admin = adminOf("Tyrell");
        var id = id(invite(admin, uniqueEmail("tyrell"), "MEMBER"));
        var otherAdmin = adminOf("Weyland");

        assertThat(post("/api/invitations/%s/resend".formatted(id), otherAdmin, "{}"))
                .hasStatus(HttpStatus.NOT_FOUND);
        assertThat(get("/api/invitations", otherAdmin))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .isEmpty();
    }

    @Test
    void anExpiredLinkCannotBeUsed() throws SQLException {
        var admin = adminOf("Soylent");
        var invitee = uniqueEmail("expired");
        var id = id(invite(admin, invitee, "MEMBER"));
        var token = inbox.awaitMessage(invitee).inviteToken();
        asOwner("update invitations set expires_at = now() - interval '1 minute' where id = '%s'".formatted(id));

        assertThat(lookup(token)).bodyJson().extractingPath("$.status").isEqualTo("EXPIRED");
        assertThat(signUp(invitee, token)).hasStatus(HttpStatus.GONE);
        assertThat(signIn(invitee)).hasStatus(HttpStatus.UNAUTHORIZED);
    }

    @Test
    void anUnknownLinkIsNotFound() {
        assertThat(lookup("not-a-real-token")).hasStatus(HttpStatus.NOT_FOUND);
    }

    /** Signs up a fresh account, creates a tenant and returns a token scoped to it. */
    private String adminOf(String tenantName) {
        var email = uniqueEmail("admin");
        var token = accessToken(mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"Test Admin\", \"password\": \"%s\"}"
                        .formatted(email, PASSWORD))
                .exchange());
        var tenantId = id(post("/api/tenants", token, "{\"name\": \"%s\"}".formatted(tenantName)));
        return accessToken(post("/api/auth/switch-tenant", token, "{\"tenantId\": \"%s\"}".formatted(tenantId)));
    }

    private MvcTestResult invite(String token, String email, String role) {
        return post("/api/invitations", token, "{\"email\": \"%s\", \"role\": \"%s\"}".formatted(email, role));
    }

    private MvcTestResult lookup(String invitationToken) {
        return mvc.post()
                .uri("/api/invitations/lookup")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"token\": \"%s\"}".formatted(invitationToken))
                .exchange();
    }

    private MvcTestResult signUp(String email, String invitationToken) {
        var invitation = invitationToken == null ? "" : ", \"invitationToken\": \"%s\"".formatted(invitationToken);
        return mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"Invitee\", \"password\": \"%s\"%s}"
                        .formatted(email, PASSWORD, invitation))
                .exchange();
    }

    private MvcTestResult signIn(String email) {
        return mvc.post()
                .uri("/api/auth/sign-in")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"password\": \"%s\"}".formatted(email, PASSWORD))
                .exchange();
    }

    private MvcTestResult post(String uri, String token, String json) {
        return mvc.post()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private MvcTestResult get(String uri, String token) {
        return mvc.get()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange();
    }

    private void asOwner(String sql) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement()) {
            statement.executeUpdate(sql);
        }
    }

    private static String accessToken(MvcTestResult result) {
        return JsonPath.read(body(result), "$.accessToken");
    }

    private static UUID id(MvcTestResult result) {
        return UUID.fromString(JsonPath.read(body(result), "$.id"));
    }

    private static String body(MvcTestResult result) {
        try {
            return result.getResponse().getContentAsString();
        } catch (java.io.UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String uniqueEmail(String name) {
        return name + "-" + UUID.randomUUID() + "@example.com";
    }
}
