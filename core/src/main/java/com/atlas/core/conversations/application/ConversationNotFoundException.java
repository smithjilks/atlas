package com.atlas.core.conversations.application;

/** No conversation with that id that the caller can see (another member's looks the same). */
public class ConversationNotFoundException extends RuntimeException {

    public ConversationNotFoundException() {
        super("Conversation not found");
    }
}
