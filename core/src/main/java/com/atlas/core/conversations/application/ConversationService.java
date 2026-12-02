package com.atlas.core.conversations.application;

import com.atlas.core.conversations.domain.Conversation;
import com.atlas.core.conversations.domain.ConversationRepository;
import com.atlas.core.conversations.domain.Message;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Members' conversations with the AI service. The AI service records each finished turn and reads
 * recent history to understand follow-up questions; the web app lists and reopens them.
 */
@Service
@PreAuthorize("hasAuthority('ASK')")
public class ConversationService {

    static final int RECENT_LIMIT = 50;
    static final int MAX_HISTORY = 20;

    private final ConversationRepository conversations;
    private final Clock clock = Clock.systemUTC();

    ConversationService(ConversationRepository conversations) {
        this.conversations = conversations;
    }

    @Transactional(readOnly = true)
    public List<Conversation> recent() {
        Sessions.requireTenant();
        return conversations.recentFor(Sessions.require().userId(), RECENT_LIMIT);
    }

    @Transactional(readOnly = true)
    public Optional<ConversationThread> find(UUID id) {
        Sessions.requireTenant();
        return conversations.find(id).map(c -> new ConversationThread(c, conversations.messages(c.id())));
    }

    /** True when it existed (and was the caller's). */
    @Transactional
    public boolean delete(UUID id) {
        Sessions.requireTenant();
        var conversation = conversations.find(id);
        conversation.ifPresent(conversations::delete);
        return conversation.isPresent();
    }

    /** The conversation's last {@code limit} messages (at most 20), oldest first. */
    @Transactional(readOnly = true)
    public List<Message> history(UUID id, int limit) {
        Sessions.requireTenant();
        var conversation = conversations.find(id).orElseThrow(ConversationNotFoundException::new);
        return conversations.lastMessages(conversation.id(), Math.clamp(limit, 1, MAX_HISTORY));
    }

    @Transactional
    public RecordedTurn record(Turn turn) {
        var tenantId = Sessions.requireTenant();
        var now = clock.instant();
        var conversation = turn.conversationId() == null
                ? conversations.save(
                        Conversation.start(tenantId, Sessions.require().userId(), turn.question(), now))
                : conversations.find(turn.conversationId()).orElseThrow(ConversationNotFoundException::new);
        var question = conversations.save(Message.question(conversation, turn.question(), now));
        var answer = conversations.save(
                Message.answer(conversation, turn.answer(), turn.citationsJson(), turn.model(), turn.provider(), now));
        conversation.touch(now);
        return new RecordedTurn(conversation.id(), question.id(), answer.id());
    }
}
