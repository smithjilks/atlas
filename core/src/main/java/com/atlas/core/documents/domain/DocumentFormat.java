package com.atlas.core.documents.domain;

import java.util.Arrays;
import java.util.Locale;
import java.util.Optional;

/**
 * The file formats Atlas can read. A file's format comes from its extension, and the stored
 * content type comes from the format rather than from what the client claimed, so downstream
 * processing sees one canonical type per format.
 */
public enum DocumentFormat {
    PDF("application/pdf", "pdf"),
    DOCX("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    HTML("text/html", "html", "htm");

    private final String contentType;
    private final String[] extensions;

    DocumentFormat(String contentType, String... extensions) {
        this.contentType = contentType;
        this.extensions = extensions;
    }

    public String contentType() {
        return contentType;
    }

    /** The format for a filename, by its extension (case-insensitive). */
    public static Optional<DocumentFormat> ofFilename(String filename) {
        var dot = filename.lastIndexOf('.');
        if (dot < 0) {
            return Optional.empty();
        }
        var extension = filename.substring(dot + 1).toLowerCase(Locale.ROOT);
        return Arrays.stream(values())
                .filter(format -> Arrays.asList(format.extensions).contains(extension))
                .findFirst();
    }
}
