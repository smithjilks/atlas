package com.atlas.core.ai.infrastructure;

import com.atlas.core.ai.domain.AnswerInstructions;
import com.atlas.core.ai.domain.AnswerInstructionsRepository;
import com.atlas.core.ai.domain.InstructionActivation;
import jakarta.persistence.EntityManager;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.stereotype.Repository;

@Repository
class JpaAnswerInstructionsRepository implements AnswerInstructionsRepository {

    private final EntityManager entityManager;

    JpaAnswerInstructionsRepository(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @Override
    public AnswerInstructions save(AnswerInstructions instructions) {
        entityManager.persist(instructions);
        return instructions;
    }

    @Override
    public InstructionActivation save(InstructionActivation activation) {
        entityManager.persist(activation);
        return activation;
    }

    @Override
    public Optional<AnswerInstructions> find(UUID id) {
        return Optional.ofNullable(entityManager.find(AnswerInstructions.class, id));
    }

    @Override
    public List<AnswerInstructions> versions() {
        return entityManager
                .createQuery("select i from AnswerInstructions i order by i.version desc", AnswerInstructions.class)
                .getResultList();
    }

    @Override
    public int latestVersion() {
        return entityManager
                .createQuery("select coalesce(max(i.version), 0) from AnswerInstructions i", Integer.class)
                .getSingleResult();
    }

    @Override
    public List<InstructionActivation> activations(int limit) {
        return entityManager
                .createQuery(
                        "select a from InstructionActivation a order by a.activatedAt desc, a.id desc",
                        InstructionActivation.class)
                .setMaxResults(limit)
                .getResultList();
    }
}
