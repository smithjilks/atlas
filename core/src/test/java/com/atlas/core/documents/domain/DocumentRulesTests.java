package com.atlas.core.documents.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.atlas.core.documents.domain.Document.StoredFile;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

class DocumentRulesTests {

    private static final String HASH = "a".repeat(64);

    @ParameterizedTest
    @CsvSource({"report.pdf, PDF", "Report.PDF, PDF", "notes.docx, DOCX", "page.html, HTML", "page.HTM, HTML"})
    void formatsComeFromTheExtension(String filename, DocumentFormat format) {
        assertThat(DocumentFormat.ofFilename(filename)).contains(format);
    }

    @ParameterizedTest
    @ValueSource(strings = {"setup.exe", "notes.doc", "README", "archive.pdf.zip", "pdf"})
    void otherFilesHaveNoFormat(String filename) {
        assertThat(DocumentFormat.ofFilename(filename)).isEmpty();
    }

    @Test
    void filenamesKeepOnlyTheLastPathSegmentWithoutControlCharacters() {
        assertThat(Document.validFilename("C:\\Users\\me\\report.pdf")).isEqualTo("report.pdf");
        assertThat(Document.validFilename("../../etc/passwd.pdf")).isEqualTo("passwd.pdf");
        assertThat(Document.validFilename("  bad\nname.pdf ")).isEqualTo("badname.pdf");
    }

    @Test
    void filenamesMustBePresentAndShort() {
        assertThatThrownBy(() -> Document.validFilename(null)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Document.validFilename("folder/")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Document.validFilename("a".repeat(252) + ".pdf"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void storedFilesNeedContentAndAValidHash() {
        assertThatThrownBy(() -> new StoredFile("a.pdf", DocumentFormat.PDF, 0, HASH, "key"))
                .hasMessageContaining("empty");
        assertThatThrownBy(() -> new StoredFile("a.pdf", DocumentFormat.PDF, 1, "xyz", "key"))
                .hasMessageContaining("SHA-256");
        assertThatThrownBy(() -> new StoredFile("a.pdf", DocumentFormat.PDF, 1, "g".repeat(64), "key"))
                .hasMessageContaining("SHA-256");
    }

    @Test
    void aNewDocumentWaitsForProcessingWithTheFormatsContentType() {
        var now = Instant.parse("2026-12-02T10:00:00Z");
        var document = Document.uploaded(
                UUID.randomUUID(),
                UUID.randomUUID(),
                new StoredFile("a.docx", DocumentFormat.DOCX, 10, HASH, "key"),
                UUID.randomUUID(),
                now);

        assertThat(document.status()).isEqualTo(DocumentStatus.UPLOADED);
        assertThat(document.contentType()).isEqualTo(DocumentFormat.DOCX.contentType());
        assertThat(document.createdAt()).isEqualTo(now).isEqualTo(document.updatedAt());
    }
}
