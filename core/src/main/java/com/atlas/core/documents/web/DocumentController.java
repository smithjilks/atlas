package com.atlas.core.documents.web;

import com.atlas.core.documents.application.DocumentService;
import com.atlas.core.documents.application.UploadedFile;
import com.atlas.core.documents.domain.Document;
import com.atlas.core.documents.domain.DocumentStatus;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/**
 * The current tenant's documents. Uploading a file the tenant already has answers 200 with the
 * existing document instead of 201.
 */
@RestController
@RequestMapping("/api/documents")
class DocumentController {

    private final DocumentService documents;

    DocumentController(DocumentService documents) {
        this.documents = documents;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    ResponseEntity<DocumentResponse> upload(@RequestPart("file") MultipartFile file) {
        var upload =
                documents.upload(new UploadedFile(file.getOriginalFilename(), file.getSize(), file::getInputStream));
        return ResponseEntity.status(upload.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(DocumentResponse.of(upload.document()));
    }

    @GetMapping
    List<DocumentResponse> list() {
        return documents.list().stream().map(DocumentResponse::of).toList();
    }

    @GetMapping("/{id}")
    ResponseEntity<DocumentResponse> get(@PathVariable UUID id) {
        return ResponseEntity.of(documents.find(id).map(DocumentResponse::of));
    }

    record DocumentResponse(
            UUID id,
            String filename,
            String contentType,
            long sizeBytes,
            DocumentStatus status,
            String failureReason,
            Integer pageCount,
            Instant createdAt,
            Instant updatedAt) {

        static DocumentResponse of(Document document) {
            return new DocumentResponse(
                    document.id(),
                    document.filename(),
                    document.contentType(),
                    document.sizeBytes(),
                    document.status(),
                    document.failureReason(),
                    document.pageCount(),
                    document.createdAt(),
                    document.updatedAt());
        }
    }
}
