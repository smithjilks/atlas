package com.atlas.core.ai.domain;

import com.atlas.core.shared.Ids;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/** An admin putting a version of the answer instructions into use, or turning them off. */
@Entity
@Table(name = "answer_instruction_activations")
public class InstructionActivation {

    @Id
    private UUID id;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @Column(name = "instructions_id")
    private UUID instructionsId;

    @Column(name = "activated_by")
    private UUID activatedBy;

    @Column(name = "activated_at")
    private Instant activatedAt;

    protected InstructionActivation() {}

    /** @param instructionsId the version to use, or null to turn the instructions off */
    public static InstructionActivation of(UUID tenantId, UUID instructionsId, UUID activatedBy, Instant now) {
        var activation = new InstructionActivation();
        activation.id = Ids.newId();
        activation.tenantId = tenantId;
        activation.instructionsId = instructionsId;
        activation.activatedBy = activatedBy;
        activation.activatedAt = now;
        return activation;
    }

    public Optional<UUID> instructionsId() {
        return Optional.ofNullable(instructionsId);
    }

    public UUID activatedBy() {
        return activatedBy;
    }

    public Instant activatedAt() {
        return activatedAt;
    }
}
