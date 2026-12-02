package com.atlas.core.conversations.application;

import com.atlas.core.conversations.domain.Conversation;
import com.atlas.core.conversations.domain.Message;
import java.util.List;

public record ConversationThread(Conversation conversation, List<Message> messages) {}
