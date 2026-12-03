package com.atlas.core.ai.domain;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** The current workspace's instruction versions and activations (row-level security picks it). */
public interface AnswerInstructionsRepository {

    AnswerInstructions save(AnswerInstructions instructions);

    InstructionActivation save(InstructionActivation activation);

    Optional<AnswerInstructions> find(UUID id);

    /** Newest first. */
    List<AnswerInstructions> versions();

    /** The highest version number written so far, 0 if none. */
    int latestVersion();

    /** Newest first. */
    List<InstructionActivation> activations(int limit);
}
