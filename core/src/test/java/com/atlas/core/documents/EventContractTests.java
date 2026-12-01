package com.atlas.core.documents;

import static org.assertj.core.api.Assertions.assertThat;

import com.atlas.core.documents.application.DocumentStatusChanged;
import com.atlas.core.documents.application.DocumentUploaded;
import com.networknt.schema.Error;
import com.networknt.schema.Schema;
import com.networknt.schema.SchemaRegistry;
import com.networknt.schema.SchemaRegistryConfig;
import com.networknt.schema.SpecificationVersion;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

/**
 * Core's side of the event contracts in {@code contracts/events}: what core publishes matches its
 * schema, and core can read every example of what the ingestion worker publishes. The worker runs
 * the mirror-image tests, so a change that breaks the other service fails a build first.
 */
class EventContractTests {

    private static final Path CONTRACTS = Path.of("..", "contracts", "events");
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final SchemaRegistry SCHEMAS = SchemaRegistry.withDefaultDialect(
            SpecificationVersion.DRAFT_2020_12,
            builder -> builder.schemaRegistryConfig(
                    SchemaRegistryConfig.builder().formatAssertionsEnabled(true).build()));

    @Test
    void documentUploadedAsCorePublishesItMatchesItsSchema() throws IOException {
        var event = new DocumentUploaded(
                DocumentUploaded.VERSION,
                UUID.randomUUID(),
                UUID.randomUUID(),
                "Employee handbook.pdf",
                "application/pdf",
                48_213,
                "c".repeat(64),
                "tenants/t/documents/" + "c".repeat(64),
                Instant.parse("2026-12-02T09:15:30.123456Z"));

        assertThat(errors("document-uploaded.v1", JSON.valueToTree(event))).isEmpty();
    }

    @Test
    void theSchemaRejectsADocumentUploadedMissingWhatTheWorkerNeeds() throws IOException {
        ObjectNode event = (ObjectNode) examples("document-uploaded.v1").getFirst();
        event.remove("storageKey");
        event.put("contentHash", "not-a-hash");

        assertThat(errors("document-uploaded.v1", event)).hasSize(2);
    }

    @Test
    void coreReadsEveryDocumentStatusChangedExample() throws IOException {
        var examples = examples("document-status-changed.v1");
        assertThat(examples).isNotEmpty();

        for (JsonNode example : examples) {
            assertThat(errors("document-status-changed.v1", example)).isEmpty();
            var event = JSON.treeToValue(example, DocumentStatusChanged.class);
            assertThat(event.documentId()).isNotNull();
            assertThat(event.tenantId()).isNotNull();
            assertThat(event.status()).isIn("PARSED", "FAILED");
            assertThat(event.occurredAt()).isNotNull();
        }
    }

    @Test
    void schemaExamplesAreValid() throws IOException {
        for (String name : List.of("document-uploaded.v1", "document-status-changed.v1")) {
            for (JsonNode example : examples(name)) {
                assertThat(errors(name, example)).as(name).isEmpty();
            }
        }
    }

    private static List<String> errors(String name, JsonNode instance) throws IOException {
        return schema(name).validate(instance).stream().map(Error::toString).toList();
    }

    private static Schema schema(String name) throws IOException {
        return SCHEMAS.getSchema(Files.readString(file(name)));
    }

    private static List<JsonNode> examples(String name) throws IOException {
        JsonNode examples = JSON.readTree(Files.readString(file(name))).get("examples");
        return examples.valueStream().map(JsonNode::deepCopy).toList();
    }

    private static Path file(String name) {
        return CONTRACTS.resolve(name + ".schema.json");
    }
}
