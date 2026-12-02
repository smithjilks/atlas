package com.atlas.core.conversations;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.TestcontainersConfiguration;
import com.jayway.jsonpath.JsonPath;
import java.io.UnsupportedEncodingException;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.List;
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

/**
 * Conversations over HTTP: the AI service saves turns and reads history for the member whose token
 * it forwards; members list, reopen and delete their own; nobody else sees them, not even admins.
 */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest(properties = "atlas.internal.service-token=" + ConversationFlowTests.SERVICE_TOKEN)
@AutoConfigureMockMvc
class ConversationFlowTests {

    static final String SERVICE_TOKEN = "test-service-token";
    private static final String PASSWORD = "correct horse battery";
    private static final String CITATIONS = """
            [{"number": 1, "documentId": "%s", "filename": "handbook.pdf", "headingPath": ["Leave"],
              "pages": [3], "snippet": "25 days"}]""".formatted(UUID.randomUUID());

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    @Test
    void theAiServiceSavesTurnsAndTheMemberReopensTheConversation() throws Exception {
        var member = Team.create(this, "Acme").join("MEMBER");

        var first = recordTurn(member.token(), null, "How much leave do we get?", "25 days a year [1].", CITATIONS);
        assertThat(first).hasStatus(HttpStatus.CREATED);
        var conversationId = JsonPath.<String>read(body(first), "$.conversationId");
        recordTurn(member.token(), conversationId, "And does it carry over?", "Up to five days [1].", CITATIONS);

        var list = get("/api/conversations", member.token());
        assertThat(list).hasStatusOk();
        assertThat(JsonPath.<List<String>>read(body(list), "$[*].title")).containsExactly("How much leave do we get?");

        var thread = get("/api/conversations/" + conversationId, member.token());
        assertThat(thread).hasStatusOk();
        assertThat(JsonPath.<List<String>>read(body(thread), "$.messages[*].role"))
                .containsExactly("USER", "ASSISTANT", "USER", "ASSISTANT");
        assertThat(JsonPath.<List<String>>read(body(thread), "$.messages[*].content"))
                .containsExactly(
                        "How much leave do we get?",
                        "25 days a year [1].",
                        "And does it carry over?",
                        "Up to five days [1].");
        assertThat(JsonPath.<String>read(body(thread), "$.messages[1].citations[0].filename"))
                .isEqualTo("handbook.pdf");
        assertThat(JsonPath.<String>read(body(thread), "$.messages[1].model")).isEqualTo("stand-in");
        assertThat(JsonPath.<Object>read(body(thread), "$.messages[0].citations"))
                .isNull();
    }

    @Test
    void historyIsTheLastMessagesOldestFirst() throws Exception {
        var member = Team.create(this, "Globex").join("MEMBER");
        var id = JsonPath.<String>read(body(recordTurn(member.token(), null, "q1", "a1", "[]")), "$.conversationId");
        recordTurn(member.token(), id, "q2", "a2", "[]");
        recordTurn(member.token(), id, "q3", "a3", "[]");

        var history = history(member.token(), id, 4, SERVICE_TOKEN);

        assertThat(history).hasStatusOk();
        assertThat(JsonPath.<List<String>>read(body(history), "$[*].content")).containsExactly("q2", "a2", "q3", "a3");
        assertThat(JsonPath.<List<String>>read(body(history), "$[*].role"))
                .containsExactly("USER", "ASSISTANT", "USER", "ASSISTANT");
    }

    @Test
    void conversationsArePrivateToTheirMemberEvenFromAdmins() throws Exception {
        var team = Team.create(this, "Initech");
        var owner = team.join("MEMBER");
        var colleague = team.join("MEMBER");
        var id = JsonPath.<String>read(
                body(recordTurn(owner.token(), null, "My salary question", "Ask HR.", "[]")), "$.conversationId");

        for (var other : List.of(colleague, team.admin())) {
            assertThat(JsonPath.<List<Object>>read(body(get("/api/conversations", other.token())), "$"))
                    .isEmpty();
            assertThat(get("/api/conversations/" + id, other.token())).hasStatus(HttpStatus.NOT_FOUND);
            assertThat(history(other.token(), id, 6, SERVICE_TOKEN)).hasStatus(HttpStatus.NOT_FOUND);
            assertThat(recordTurn(other.token(), id, "Sneaky follow-up", "No.", "[]"))
                    .hasStatus(HttpStatus.NOT_FOUND);
            assertThat(delete(other.token(), id)).hasStatus(HttpStatus.NOT_FOUND);
        }
        assertThat(count("select count(*) from messages where conversation_id = '%s'".formatted(id)))
                .isEqualTo(2);
    }

    @Test
    void anotherWorkspacesTokenCantReachTheConversation() throws Exception {
        var acme = Team.create(this, "Umbrella");
        var id = JsonPath.<String>read(
                body(recordTurn(acme.admin().token(), null, "Question", "Answer", "[]")), "$.conversationId");
        var elsewhere = Team.create(this, "Hooli");

        assertThat(get("/api/conversations/" + id, elsewhere.admin().token())).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(history(elsewhere.admin().token(), id, 6, SERVICE_TOKEN)).hasStatus(HttpStatus.NOT_FOUND);
    }

    @Test
    void internalCallsNeedTheServiceToken() throws Exception {
        var member = Team.create(this, "Soylent").join("MEMBER");
        var id = JsonPath.<String>read(body(recordTurn(member.token(), null, "q", "a", "[]")), "$.conversationId");

        assertThat(history(member.token(), id, 6, null)).hasStatus(HttpStatus.FORBIDDEN);
        assertThat(history(member.token(), id, 6, "wrong-token")).hasStatus(HttpStatus.FORBIDDEN);
        var withoutToken = mvc.post()
                .uri("/internal/conversations/turns")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + member.token())
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"question\": \"q\", \"answer\": \"a\"}")
                .exchange();
        assertThat(withoutToken).hasStatus(HttpStatus.FORBIDDEN);
    }

    @Test
    void deletingAConversationRemovesItsMessages() throws Exception {
        var member = Team.create(this, "Cyberdyne").join("EDITOR");
        var id = JsonPath.<String>read(body(recordTurn(member.token(), null, "q", "a", "[]")), "$.conversationId");

        assertThat(delete(member.token(), id)).hasStatus(HttpStatus.NO_CONTENT);

        assertThat(get("/api/conversations/" + id, member.token())).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(count("select count(*) from messages where conversation_id = '%s'".formatted(id)))
                .isZero();
    }

    @Test
    void badTurnsAreRejected() throws Exception {
        var member = Team.create(this, "Tyrell").join("MEMBER");

        assertThat(recordTurn(member.token(), null, "  ", "a", "[]")).hasStatus(HttpStatus.BAD_REQUEST);
        assertThat(recordTurn(member.token(), null, "q", "a", "{\"number\": 1}"))
                .hasStatus(HttpStatus.BAD_REQUEST);
        assertThat(recordTurn(member.token(), null, "q".repeat(4_001), "a", "[]"))
                .hasStatus(HttpStatus.BAD_REQUEST);
        assertThat(recordTurn(member.token(), UUID.randomUUID().toString(), "q", "a", "[]"))
                .hasStatus(HttpStatus.NOT_FOUND);
        assertThat(JsonPath.<List<Object>>read(body(get("/api/conversations", member.token())), "$"))
                .isEmpty();
    }

    // --- fixtures -------------------------------------------------------------------------------

    record Person(UUID id, String token) {}

    record Team(ConversationFlowTests tests, UUID tenantId, Person admin) {

        static Team create(ConversationFlowTests tests, String name) throws Exception {
            var admin = tests.signUp("admin");
            var tenant = tests.post("/api/tenants", admin.token(), "{\"name\": \"%s\"}".formatted(name));
            var tenantId = UUID.fromString(JsonPath.read(body(tenant), "$.id"));
            return new Team(tests, tenantId, tests.switchTo(admin, tenantId));
        }

        Person join(String role) throws Exception {
            var person = tests.signUp(role.toLowerCase());
            tests.asOwner("insert into memberships (tenant_id, user_id, role) values ('%s', '%s', '%s')"
                    .formatted(tenantId, person.id(), role));
            return tests.switchTo(person, tenantId);
        }
    }

    private MvcTestResult recordTurn(
            String token, String conversationId, String question, String answer, String citations) {
        var json = """
                {"conversationId": %s, "question": "%s", "answer": "%s", "citations": %s,
                 "model": "stand-in", "provider": "OLLAMA"}""".formatted(
                        conversationId == null ? "null" : "\"" + conversationId + "\"", question, answer, citations);
        return mvc.post()
                .uri("/internal/conversations/turns")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .header("X-Atlas-Service-Token", SERVICE_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json)
                .exchange();
    }

    private MvcTestResult history(String token, String conversationId, int limit, String serviceToken) {
        var request = mvc.get()
                .uri("/internal/conversations/{id}/history?limit={limit}", conversationId, limit)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token);
        if (serviceToken != null) {
            request = request.header("X-Atlas-Service-Token", serviceToken);
        }
        return request.exchange();
    }

    private Person signUp(String name) throws Exception {
        var email = name + "-" + UUID.randomUUID() + "@example.com";
        var result = mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"%s\", \"password\": \"%s\"}"
                        .formatted(email, name, PASSWORD))
                .exchange();
        return new Person(UUID.fromString(JsonPath.read(body(result), "$.user.id")), accessToken(result));
    }

    private Person switchTo(Person person, UUID tenantId) throws Exception {
        var result = post("/api/auth/switch-tenant", person.token(), "{\"tenantId\": \"%s\"}".formatted(tenantId));
        return new Person(person.id(), accessToken(result));
    }

    private MvcTestResult get(String uri, String token) {
        return mvc.get()
                .uri(uri)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .exchange();
    }

    private MvcTestResult delete(String token, String id) {
        return mvc.delete()
                .uri("/api/conversations/" + id)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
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

    private void asOwner(String sql) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement()) {
            statement.executeUpdate(sql);
        }
    }

    private long count(String sql) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.createStatement();
                var rows = statement.executeQuery(sql)) {
            rows.next();
            return rows.getLong(1);
        }
    }

    private static String accessToken(MvcTestResult result) throws UnsupportedEncodingException {
        return JsonPath.read(body(result), "$.accessToken");
    }

    private static String body(MvcTestResult result) throws UnsupportedEncodingException {
        return result.getResponse().getContentAsString();
    }
}
