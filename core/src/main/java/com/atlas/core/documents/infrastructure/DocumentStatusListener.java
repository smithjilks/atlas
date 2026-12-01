package com.atlas.core.documents.infrastructure;

import com.atlas.core.documents.application.DocumentProcessing;
import com.atlas.core.documents.application.DocumentStatusChanged;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.KafkaHeaders;
import org.springframework.messaging.handler.annotation.Header;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/**
 * Consumes the ingestion worker's status events. Offsets are committed after the listener
 * returns, so an event is applied at least once; applying it is idempotent.
 */
@Component
class DocumentStatusListener {

    private static final Logger log = LoggerFactory.getLogger(DocumentStatusListener.class);

    private final DocumentProcessing processing;
    private final JsonMapper json;

    DocumentStatusListener(DocumentProcessing processing, JsonMapper json) {
        this.processing = processing;
        this.json = json;
    }

    @KafkaListener(topics = "${atlas.documents.status-topic:atlas.document.status}", groupId = "atlas-core")
    void onStatus(
            String payload,
            @Header(name = "eventType", required = false) String eventType,
            @Header(KafkaHeaders.RECEIVED_KEY) String key) {
        if (!DocumentStatusChanged.EVENT_TYPE.equals(eventType)) {
            log.debug("Skipping event of type {} for {}", eventType, key);
            return;
        }
        var event = json.readValue(payload, DocumentStatusChanged.class);
        if (processing.apply(event)) {
            log.info("Document {} is now {}", event.documentId(), event.status());
        }
    }
}
