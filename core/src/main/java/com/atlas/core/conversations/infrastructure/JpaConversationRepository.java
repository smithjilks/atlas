package com.atlas.core.conversations.infrastructure;

import com.atlas.core.conversations.domain.Conversation;
import com.atlas.core.conversations.domain.ConversationRepository;
import com.atlas.core.conversations.domain.Message;
import jakarta.persistence.EntityManager;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

/** Row-level security already limits every query to the caller's own conversations. */
@Repository
class JpaConversationRepository implements ConversationRepository {

    private final EntityManager entityManager;

    JpaConversationRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public List<Conversation> recentFor(UUID userId, int limit) {
        return entityManager
                .createQuery(
                        "select c from Conversation c where c.userId = :user order by c.updatedAt desc",
                        Conversation.class)
                .setParameter("user", userId)
                .setMaxResults(limit)
                .getResultList();
    }

    @Override
    public Optional<Conversation> find(UUID id) {
        return Optional.ofNullable(entityManager.find(Conversation.class, id));
    }

    @Override
    public List<Message> messages(UUID conversationId) {
        return entityManager
                .createQuery(
                        "select m from Message m where m.conversationId = :conversation order by m.seq", Message.class)
                .setParameter("conversation", conversationId)
                .getResultList();
    }

    @Override
    public List<Message> lastMessages(UUID conversationId, int limit) {
        var newestFirst = entityManager
                .createQuery(
                        "select m from Message m where m.conversationId = :conversation order by m.seq desc",
                        Message.class)
                .setParameter("conversation", conversationId)
                .setMaxResults(limit)
                .getResultList();
        return newestFirst.reversed();
    }

    @Override
    public Conversation save(Conversation conversation) {
        if (!entityManager.contains(conversation)) {
            entityManager.persist(conversation);
        }
        return conversation;
    }

    @Override
    public Message save(Message message) {
        entityManager.persist(message);
        return message;
    }

    @Override
    public void delete(Conversation conversation) {
        entityManager.remove(conversation);
    }
}
