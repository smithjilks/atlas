package com.atlas.core.conversations.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/** A member's thread of questions and answers in one workspace; only that member sees it. */
@Entity
@Table(name = "conversations")
public class Conversation {

    static final int MAX_TITLE_LENGTH = 80;

    @Id
    private UUID id;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @Column(name = "user_id")
    private UUID userId;

    private String title;

    @Column(name = "created_at")
    private Instant createdAt;

    @Column(name = "updated_at")
    private Instant updatedAt;

    protected Conversation() {}

    /** A new conversation, titled after its first question. */
    public static Conversation start(UUID tenantId, UUID userId, String firstQuestion, Instant now) {
        var conversation = new Conversation();
        conversation.id = Ids.newId();
        conversation.tenantId = tenantId;
        conversation.userId = userId;
        conversation.title = titleFrom(firstQuestion);
        conversation.createdAt = now;
        conversation.updatedAt = now;
        return conversation;
    }

    /** The question's first line, whitespace collapsed, cut at a word near 80 characters. */
    static String titleFrom(String question) {
        var line = question.strip().lines().findFirst().orElse("").replaceAll("\\s+", " ");
        if (line.isEmpty()) {
            return "New conversation";
        }
        if (line.length() <= MAX_TITLE_LENGTH) {
            return line;
        }
        var cut = line.substring(0, MAX_TITLE_LENGTH - 1);
        var lastSpace = cut.lastIndexOf(' ');
        return (lastSpace > MAX_TITLE_LENGTH / 2 ? cut.substring(0, lastSpace) : cut).stripTrailing() + "…";
    }

    public void touch(Instant now) {
        this.updatedAt = now;
    }

    public UUID id() {
        return id;
    }

    public UUID tenantId() {
        return tenantId;
    }

    public UUID userId() {
        return userId;
    }

    public String title() {
        return title;
    }

    public Instant createdAt() {
        return createdAt;
    }

    public Instant updatedAt() {
        return updatedAt;
    }
}
