package com.atlas.core.auth.infrastructure;

import com.atlas.core.auth.domain.RefreshToken;
import com.atlas.core.auth.domain.SignInSession;
import com.atlas.core.auth.domain.SignInSessionRepository;
import jakarta.persistence.EntityManager;
import jakarta.persistence.LockModeType;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class JpaSignInSessionRepository implements SignInSessionRepository {

    private final EntityManager entityManager;
    private final JdbcClient jdbc;

    JpaSignInSessionRepository(EntityManager entityManager, JdbcClient jdbc) {
        this.entityManager = entityManager;
        this.jdbc = jdbc;
    }

    @Override
    public void add(SignInSession session) {
        entityManager.persist(session);
    }

    @Override
    public void add(RefreshToken token) {
        entityManager.persist(token);
    }

    @Override
    public Optional<SignInSession> find(UUID sessionId) {
        return Optional.ofNullable(entityManager.find(SignInSession.class, sessionId));
    }

    @Override
    public Optional<RefreshToken> lockToken(UUID tokenId) {
        return Optional.ofNullable(entityManager.find(RefreshToken.class, tokenId, LockModeType.PESSIMISTIC_WRITE));
    }

    @Override
    public Optional<TokenOwner> ownerOf(String tokenHash) {
        return jdbc.sql("select id, user_id from refresh_token_owner(?)")
                .param(tokenHash)
                .query((rs, row) -> new TokenOwner(rs.getObject("id", UUID.class), rs.getObject("user_id", UUID.class)))
                .optional();
    }

    @Override
    public int purgeEndedBefore(Instant time) {
        return jdbc.sql("select purge_sign_in_sessions(?)")
                .param(Timestamp.from(time))
                .query(Integer.class)
                .single();
    }
}
