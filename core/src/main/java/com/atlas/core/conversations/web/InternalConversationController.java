package com.atlas.core.conversations.web;

import com.atlas.core.conversations.application.ConversationService;
import com.atlas.core.conversations.application.RecordedTurn;
import com.atlas.core.conversations.application.Turn;
import com.atlas.core.conversations.domain.Message;
import com.atlas.core.conversations.domain.MessageRole;
import com.atlas.core.shared.ServiceTokenCheck;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.JsonNode;

/**
 * For the AI service, acting for the member whose token it forwards: read a conversation's recent
 * messages to understand a follow-up, and save each finished turn. Needs the service token too.
 */
@RestController
class InternalConversationController {

    private final ConversationService conversations;
    private final ServiceTokenCheck serviceToken;

    InternalConversationController(ConversationService conversations, ServiceTokenCheck serviceToken) {
        this.conversations = conversations;
        this.serviceToken = serviceToken;
    }

    @GetMapping("/internal/conversations/{id}/history")
    ResponseEntity<List<HistoryMessage>> history(
            @PathVariable UUID id,
            @RequestParam(defaultValue = "6") int limit,
            @RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        return ResponseEntity.ok(conversations.history(id, limit).stream()
                .map(HistoryMessage::of)
                .toList());
    }

    @PostMapping("/internal/conversations/turns")
    ResponseEntity<RecordedTurn> record(
            @RequestBody TurnRequest request,
            @RequestHeader(name = ServiceTokenCheck.HEADER, required = false) String token) {
        if (!serviceToken.accepts(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        if (request.citations() != null && !request.citations().isArray()) {
            throw new IllegalArgumentException("citations must be a JSON array");
        }
        var citations = request.citations() == null ? "[]" : request.citations().toString();
        var recorded = conversations.record(new Turn(
                request.conversationId(),
                request.question(),
                request.answer(),
                citations,
                request.model(),
                request.provider()));
        return ResponseEntity.status(HttpStatus.CREATED).body(recorded);
    }

    record HistoryMessage(MessageRole role, String content) {
        static HistoryMessage of(Message m) {
            return new HistoryMessage(m.role(), m.content());
        }
    }

    record TurnRequest(
            UUID conversationId, String question, String answer, JsonNode citations, String model, String provider) {}
}
