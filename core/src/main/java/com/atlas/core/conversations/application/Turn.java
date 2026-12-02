package com.atlas.core.conversations.application;

import java.util.UUID;

/**
 * A question and the answer the AI service gave, to add to a conversation (or start one when
 * {@code conversationId} is null). {@code citationsJson} is a JSON array.
 */
public record Turn(
        UUID conversationId, String question, String answer, String citationsJson, String model, String provider) {}
