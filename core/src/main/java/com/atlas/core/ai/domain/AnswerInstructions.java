package com.atlas.core.ai.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/**
 * One version of a workspace's answer instructions: a system prompt and an answer format, either
 * of which may be empty. Versions never change once written, so the history is an audit trail.
 */
@Entity
@Table(name = "answer_instructions")
public class AnswerInstructions {

    public static final int MAX_SYSTEM_PROMPT_LENGTH = 4000;
    public static final int MAX_ANSWER_FORMAT_LENGTH = 2000;
    public static final int MAX_NOTE_LENGTH = 200;

    @Id
    private UUID id;

    @Column(name = "tenant_id")
    private UUID tenantId;

    private int version;

    @Column(name = "system_prompt")
    private String systemPrompt;

    @Column(name = "answer_format")
    private String answerFormat;

    private String note;

    @Column(name = "created_by")
    private UUID createdBy;

    @Column(name = "created_at")
    private Instant createdAt;

    protected AnswerInstructions() {}

    public static AnswerInstructions write(
            UUID tenantId,
            int version,
            String systemPrompt,
            String answerFormat,
            String note,
            UUID createdBy,
            Instant now) {
        var prompt = clean(systemPrompt);
        var format = clean(answerFormat);
        var why = clean(note);
        if (prompt.isEmpty() && format.isEmpty()) {
            throw new IllegalArgumentException("Write a system prompt, an answer format or both");
        }
        if (prompt.length() > MAX_SYSTEM_PROMPT_LENGTH) {
            throw new IllegalArgumentException(
                    "Keep the system prompt under %d characters".formatted(MAX_SYSTEM_PROMPT_LENGTH));
        }
        if (format.length() > MAX_ANSWER_FORMAT_LENGTH) {
            throw new IllegalArgumentException(
                    "Keep the answer format under %d characters".formatted(MAX_ANSWER_FORMAT_LENGTH));
        }
        if (why.length() > MAX_NOTE_LENGTH) {
            throw new IllegalArgumentException("Keep the note under %d characters".formatted(MAX_NOTE_LENGTH));
        }
        var instructions = new AnswerInstructions();
        instructions.id = Ids.newId();
        instructions.tenantId = tenantId;
        instructions.version = version;
        instructions.systemPrompt = prompt;
        instructions.answerFormat = format;
        instructions.note = why;
        instructions.createdBy = createdBy;
        instructions.createdAt = now;
        return instructions;
    }

    private static String clean(String text) {
        return text == null ? "" : text.strip();
    }

    public UUID id() {
        return id;
    }

    public int version() {
        return version;
    }

    public String systemPrompt() {
        return systemPrompt;
    }

    public String answerFormat() {
        return answerFormat;
    }

    public String note() {
        return note;
    }

    public UUID createdBy() {
        return createdBy;
    }

    public Instant createdAt() {
        return createdAt;
    }
}
