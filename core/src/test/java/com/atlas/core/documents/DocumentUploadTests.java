package com.atlas.core.documents;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.atlas.core.TestBucket;
import com.atlas.core.TestcontainersConfiguration;
import com.atlas.core.shared.Outbox;
import com.jayway.jsonpath.JsonPath;
import java.io.UnsupportedEncodingException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.assertj.MvcTestResult;
import org.springframework.transaction.IllegalTransactionStateException;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Uploading documents over HTTP: storage, the outbox event, duplicates, permissions and tenant isolation. */
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class DocumentUploadTests {

    private static final String PASSWORD = "correct horse battery";
    private static final String PDF = "application/pdf";

    @Autowired
    MockMvcTester mvc;

    @Autowired
    PostgreSQLContainer postgres;

    @Autowired
    TestBucket bucket;

    @Autowired
    Outbox outbox;

    @Test
    void anEditorUploadsAFileThatIsStoredAndRecorded() throws Exception {
        var team = Team.create(this, "Acme");
        var editor = team.join("EDITOR");
        var bytes = uniquePdf();

        var result = upload(editor.token(), "reports/Q3 report.PDF", "application/octet-stream", bytes);

        assertThat(result).hasStatus(HttpStatus.CREATED);
        var json = assertThat(result).bodyJson();
        json.extractingPath("$.filename").isEqualTo("Q3 report.PDF");
        json.extractingPath("$.contentType").isEqualTo(PDF);
        json.extractingPath("$.sizeBytes").isEqualTo(bytes.length);
        json.extractingPath("$.status").isEqualTo("UPLOADED");
        var key = "tenants/%s/documents/%s".formatted(team.tenantId(), sha256(bytes));
        assertThat(bucket.read(key)).isEqualTo(bytes);
        assertThat(get("/api/documents/" + id(result), editor.token())).hasStatusOk();
    }

    @Test
    void uploadingTheSameFileAgainReturnsTheExistingDocument() throws Exception {
        var team = Team.create(this, "Globex");
        var bytes = uniquePdf();

        var first = upload(team.admin().token(), "handbook.pdf", PDF, bytes);
        var second = upload(team.admin().token(), "handbook (copy).pdf", PDF, bytes);

        assertThat(first).hasStatus(HttpStatus.CREATED);
        assertThat(second).hasStatus(HttpStatus.OK);
        assertThat(id(second)).isEqualTo(id(first));
        assertThat(get("/api/documents", team.admin().token()))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .hasSize(1);
    }

    @Test
    void anUploadPublishesOneDocumentUploadedEventThroughTheOutbox() throws Exception {
        var team = Team.create(this, "Soylent");
        var bytes = uniquePdf();

        var id = id(upload(team.admin().token(), "manual.pdf", PDF, bytes));
        upload(team.admin().token(), "manual.pdf", PDF, bytes);

        var events = outboxEvents(id);
        assertThat(events).hasSize(1);
        var event = events.getFirst();
        assertThat(event.get("aggregate_type")).isEqualTo("document");
        assertThat(event.get("event_type")).isEqualTo("DocumentUploaded");
        assertThat(event.get("tenant_id")).isEqualTo(team.tenantId().toString());
        var payload = event.get("payload");
        assertThat((Integer) JsonPath.read(payload, "$.version")).isEqualTo(1);
        assertThat((String) JsonPath.read(payload, "$.documentId")).isEqualTo(id.toString());
        assertThat((String) JsonPath.read(payload, "$.tenantId"))
                .isEqualTo(team.tenantId().toString());
        assertThat((String) JsonPath.read(payload, "$.contentHash")).isEqualTo(sha256(bytes));
        assertThat((String) JsonPath.read(payload, "$.storageKey"))
                .isEqualTo("tenants/%s/documents/%s".formatted(team.tenantId(), sha256(bytes)));
        assertThat((String) JsonPath.read(payload, "$.contentType")).isEqualTo(PDF);
    }

    @Test
    void theOutboxOnlyWritesInsideATransaction() {
        assertThatThrownBy(() -> outbox.publish(UUID.randomUUID(), "document", "x", "Test", Map.of()))
                .isInstanceOf(IllegalTransactionStateException.class);
    }

    @Test
    void membersCanReadDocumentsButNotUpload() throws Exception {
        var team = Team.create(this, "Initech");
        var member = team.join("MEMBER");
        upload(team.admin().token(), "policy.html", "text/html", "<h1>Policy</h1>".getBytes(StandardCharsets.UTF_8));

        assertThat(upload(member.token(), "notes.pdf", PDF, uniquePdf())).hasStatus(HttpStatus.FORBIDDEN);
        var list = get("/api/documents", member.token());
        assertThat(list).hasStatusOk();
        assertThat(list).bodyJson().extractingPath("$[0].filename").isEqualTo("policy.html");
        assertThat(list).bodyJson().extractingPath("$[0].contentType").isEqualTo("text/html");
    }

    @Test
    void unsupportedAndEmptyFilesAreRefused() throws Exception {
        var team = Team.create(this, "Hooli");
        var token = team.admin().token();

        var exe = upload(token, "setup.exe", "application/octet-stream", new byte[] {1, 2, 3});
        assertThat(exe).hasStatus(HttpStatus.UNSUPPORTED_MEDIA_TYPE);
        assertThat(exe).bodyJson().extractingPath("$.reason").isEqualTo("UNSUPPORTED_FORMAT");
        assertThat(upload(token, "empty.pdf", PDF, new byte[0])).hasStatus(HttpStatus.BAD_REQUEST);
        assertThat(mvc.post()
                        .uri("/api/documents")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .multipart()
                        .file(new MockMultipartFile("other", "a.pdf", PDF, uniquePdf())))
                .hasStatus(HttpStatus.BAD_REQUEST);
    }

    @Test
    void anotherTenantCannotSeeTheDocument() throws Exception {
        var team = Team.create(this, "Umbrella");
        var other = Team.create(this, "Tyrell");
        var bytes = uniquePdf();
        var uploaded = upload(team.admin().token(), "secret.pdf", PDF, bytes);

        assertThat(get("/api/documents/" + id(uploaded), other.admin().token())).hasStatus(HttpStatus.NOT_FOUND);
        assertThat(get("/api/documents", other.admin().token()))
                .bodyJson()
                .extractingPath("$")
                .asArray()
                .isEmpty();
        // The same bytes in another tenant are a separate document.
        assertThat(upload(other.admin().token(), "secret.pdf", PDF, bytes)).hasStatus(HttpStatus.CREATED);
    }

    @Test
    void uploadingNeedsATenant() throws Exception {
        var person = signUp("loner");

        assertThat(upload(person.token(), "a.pdf", PDF, uniquePdf())).hasStatus(HttpStatus.FORBIDDEN);
    }

    // --- fixtures -------------------------------------------------------------------------------

    record Person(UUID id, String token) {}

    /** A tenant with its admin; others are added straight to the database, as owner, for brevity. */
    record Team(DocumentUploadTests tests, UUID tenantId, Person admin) {

        static Team create(DocumentUploadTests tests, String name) {
            var admin = tests.signUp("admin");
            var tenant = tests.post("/api/tenants", admin.token(), "{\"name\": \"%s\"}".formatted(name));
            var tenantId = UUID.fromString(JsonPath.read(body(tenant), "$.id"));
            return new Team(tests, tenantId, tests.switchTo(admin, tenantId));
        }

        Person join(String role) throws SQLException {
            var person = tests.signUp(role.toLowerCase());
            tests.asOwner("insert into memberships (tenant_id, user_id, role) values ('%s', '%s', '%s')"
                    .formatted(tenantId, person.id(), role));
            return tests.switchTo(person, tenantId);
        }
    }

    private Person signUp(String name) {
        var email = name + "-" + UUID.randomUUID() + "@example.com";
        var result = mvc.post()
                .uri("/api/auth/sign-up")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"%s\", \"displayName\": \"%s\", \"password\": \"%s\"}"
                        .formatted(email, name, PASSWORD))
                .exchange();
        return new Person(UUID.fromString(JsonPath.read(body(result), "$.user.id")), accessToken(result));
    }

    private Person switchTo(Person person, UUID tenantId) {
        var result = post("/api/auth/switch-tenant", person.token(), "{\"tenantId\": \"%s\"}".formatted(tenantId));
        return new Person(person.id(), accessToken(result));
    }

    private MvcTestResult upload(String token, String filename, String contentType, byte[] bytes) {
        return mvc.post()
                .uri("/api/documents")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .multipart()
                .file(new MockMultipartFile("file", filename, contentType, bytes))
                .exchange();
    }

    private MvcTestResult get(String uri, String token) {
        return mvc.get()
                .uri(uri)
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

    private List<Map<String, String>> outboxEvents(UUID documentId) throws SQLException {
        try (var connection = DriverManager.getConnection(
                        postgres.getJdbcUrl(), postgres.getUsername(), postgres.getPassword());
                var statement = connection.prepareStatement("""
                        select tenant_id, aggregate_type, event_type, payload from outbox_events
                        where aggregate_id = ?
                        """)) {
            statement.setString(1, documentId.toString());
            var events = new ArrayList<Map<String, String>>();
            try (var rows = statement.executeQuery()) {
                while (rows.next()) {
                    events.add(Map.of(
                            "tenant_id", rows.getString("tenant_id"),
                            "aggregate_type", rows.getString("aggregate_type"),
                            "event_type", rows.getString("event_type"),
                            "payload", rows.getString("payload")));
                }
            }
            return events;
        }
    }

    /** Different bytes each call, so tests don't collide on the per-tenant duplicate check. */
    private static byte[] uniquePdf() {
        return ("%PDF-1.7\n% " + UUID.randomUUID() + "\n%%EOF\n").getBytes(StandardCharsets.US_ASCII);
    }

    private static String sha256(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static UUID id(MvcTestResult result) {
        return UUID.fromString(JsonPath.read(body(result), "$.id"));
    }

    private static String accessToken(MvcTestResult result) {
        return JsonPath.read(body(result), "$.accessToken");
    }

    private static String body(MvcTestResult result) {
        try {
            return result.getResponse().getContentAsString();
        } catch (UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }
}
