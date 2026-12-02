package com.atlas.core.conversations.web;

import com.atlas.core.conversations.application.ConversationService;
import com.atlas.core.conversations.application.ConversationThread;
import com.atlas.core.conversations.domain.Conversation;
import com.atlas.core.conversations.domain.Message;
import com.atlas.core.conversations.domain.MessageRole;
import com.fasterxml.jackson.annotation.JsonRawValue;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** The signed-in member's own conversations; other members' are never listed or found. */
@RestController
@RequestMapping("/api/conversations")
class ConversationController {

    private final ConversationService conversations;

    ConversationController(ConversationService conversations) {
        this.conversations = conversations;
    }

    @GetMapping
    List<ConversationSummary> recent() {
        return conversations.recent().stream().map(ConversationSummary::of).toList();
    }

    @GetMapping("/{id}")
    ResponseEntity<ConversationResponse> get(@PathVariable UUID id) {
        return ResponseEntity.of(conversations.find(id).map(ConversationResponse::of));
    }

    @DeleteMapping("/{id}")
    ResponseEntity<Void> delete(@PathVariable UUID id) {
        return conversations.delete(id)
                ? ResponseEntity.noContent().build()
                : ResponseEntity.notFound().build();
    }

    record ConversationSummary(UUID id, String title, Instant createdAt, Instant updatedAt) {
        static ConversationSummary of(Conversation c) {
            return new ConversationSummary(c.id(), c.title(), c.createdAt(), c.updatedAt());
        }
    }

    record ConversationResponse(
            UUID id, String title, Instant createdAt, Instant updatedAt, List<MessageResponse> messages) {
        static ConversationResponse of(ConversationThread thread) {
            var c = thread.conversation();
            return new ConversationResponse(
                    c.id(),
                    c.title(),
                    c.createdAt(),
                    c.updatedAt(),
                    thread.messages().stream().map(MessageResponse::of).toList());
        }
    }

    /** {@code citations} is passed through as the JSON array the AI service saved. */
    record MessageResponse(
            UUID id,
            MessageRole role,
            String content,
            @JsonRawValue String citations,
            String model,
            String provider,
            Instant createdAt) {
        static MessageResponse of(Message m) {
            return new MessageResponse(
                    m.id(), m.role(), m.content(), m.citations(), m.model(), m.provider(), m.createdAt());
        }
    }
}
