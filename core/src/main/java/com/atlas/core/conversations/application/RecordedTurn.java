package com.atlas.core.conversations.application;

import java.util.UUID;

public record RecordedTurn(UUID conversationId, UUID questionId, UUID answerId) {}
