package com.atlas.core.conversations.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * One side of a turn: the member's question, or the answer with the sources it cites. Citations are
 * kept as the AI service sent them (a JSON array); core doesn't interpret them.
 */
@Entity
@Table(name = "messages")
public class Message {

    public static final int MAX_QUESTION_LENGTH = 4_000;
    public static final int MAX_ANSWER_LENGTH = 50_000;

    @Id
    private UUID id;

    @Column(name = "conversation_id")
    private UUID conversationId;

    @Column(name = "tenant_id")
    private UUID tenantId;

    /** Order within the conversation; assigned by the database. */
    @Column(insertable = false, updatable = false)
    private Long seq;

    @Enumerated(EnumType.STRING)
    private MessageRole role;

    private String content;

    @JdbcTypeCode(SqlTypes.JSON)
    private String citations;

    private String model;

    private String provider;

    @Column(name = "created_at")
    private Instant createdAt;

    protected Message() {}

    public static Message question(Conversation conversation, String text, Instant now) {
        if (text == null || text.isBlank()) {
            throw new IllegalArgumentException("A question is required");
        }
        if (text.length() > MAX_QUESTION_LENGTH) {
            throw new IllegalArgumentException("Questions are at most " + MAX_QUESTION_LENGTH + " characters");
        }
        return create(conversation, MessageRole.USER, text.strip(), null, null, null, now);
    }

    public static Message answer(
            Conversation conversation, String text, String citationsJson, String model, String provider, Instant now) {
        if (text == null || text.isBlank()) {
            throw new IllegalArgumentException("An answer is required");
        }
        if (text.length() > MAX_ANSWER_LENGTH) {
            throw new IllegalArgumentException("Answers are at most " + MAX_ANSWER_LENGTH + " characters");
        }
        return create(conversation, MessageRole.ASSISTANT, text, citationsJson, model, provider, now);
    }

    private static Message create(
            Conversation conversation,
            MessageRole role,
            String content,
            String citations,
            String model,
            String provider,
            Instant now) {
        var message = new Message();
        message.id = Ids.newId();
        message.conversationId = conversation.id();
        message.tenantId = conversation.tenantId();
        message.role = role;
        message.content = content;
        message.citations = citations;
        message.model = model;
        message.provider = provider;
        message.createdAt = now;
        return message;
    }

    public UUID id() {
        return id;
    }

    public UUID conversationId() {
        return conversationId;
    }

    public MessageRole role() {
        return role;
    }

    public String content() {
        return content;
    }

    /** The cited sources as a JSON array, or null for questions. */
    public String citations() {
        return citations;
    }

    public String model() {
        return model;
    }

    public String provider() {
        return provider;
    }

    public Instant createdAt() {
        return createdAt;
    }
}
