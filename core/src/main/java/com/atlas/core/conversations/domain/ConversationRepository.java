package com.atlas.core.conversations.domain;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface ConversationRepository {

    /** The user's conversations in the current workspace, most recently active first. */
    List<Conversation> recentFor(UUID userId, int limit);

    Optional<Conversation> find(UUID id);

    /** All of a conversation's messages, oldest first. */
    List<Message> messages(UUID conversationId);

    /** The conversation's last messages, oldest first. */
    List<Message> lastMessages(UUID conversationId, int limit);

    Conversation save(Conversation conversation);

    Message save(Message message);

    void delete(Conversation conversation);
}
