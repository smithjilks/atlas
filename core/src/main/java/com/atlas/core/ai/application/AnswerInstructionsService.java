package com.atlas.core.ai.application;

import com.atlas.core.ai.domain.AnswerInstructions;
import com.atlas.core.ai.domain.AnswerInstructionsRepository;
import com.atlas.core.ai.domain.InstructionActivation;
import com.atlas.core.identity.AccountView;
import com.atlas.core.identity.Accounts;
import com.atlas.core.shared.Sessions;
import java.time.Clock;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.Collectors;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * A workspace's answer instructions: admins write versions, activate one (or none) and roll back by
 * activating an older one; the AI service adds the active version to every prompt.
 */
@Service
public class AnswerInstructionsService {

    static final int HISTORY_LIMIT = 50;

    private final AnswerInstructionsRepository instructions;
    private final Accounts accounts;
    private final Clock clock = Clock.systemUTC();

    AnswerInstructionsService(AnswerInstructionsRepository instructions, Accounts accounts) {
        this.instructions = instructions;
        this.accounts = accounts;
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional(readOnly = true)
    public History history() {
        Sessions.requireTenant();
        var versions = instructions.versions();
        var activations = instructions.activations(HISTORY_LIMIT);
        var people = new HashSet<UUID>();
        versions.forEach(v -> people.add(v.createdBy()));
        activations.forEach(a -> people.add(a.activatedBy()));
        people.remove(null);
        var names =
                accounts.findAll(people).stream().collect(Collectors.toMap(AccountView::id, AccountView::displayName));
        var active = activations.stream().findFirst().flatMap(InstructionActivation::instructionsId);
        return new History(active, versions, activations, names);
    }

    /** Writes a new version, and puts it into use straight away if asked. */
    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public AnswerInstructions write(String systemPrompt, String answerFormat, String note, boolean activate) {
        var tenantId = Sessions.requireTenant();
        var author = Sessions.require().userId();
        var now = clock.instant();
        var written = instructions.save(AnswerInstructions.write(
                tenantId, instructions.latestVersion() + 1, systemPrompt, answerFormat, note, author, now));
        if (activate) {
            instructions.save(InstructionActivation.of(tenantId, written.id(), author, now));
        }
        return written;
    }

    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public void activate(UUID versionId) {
        var version = instructions.find(versionId).orElseThrow(InstructionsNotFoundException::new);
        instructions.save(InstructionActivation.of(
                Sessions.requireTenant(), version.id(), Sessions.require().userId(), clock.instant()));
    }

    /** Answers go back to the platform's own instructions alone. */
    @PreAuthorize("hasAuthority('SETTINGS_MANAGE')")
    @Transactional
    public void turnOff() {
        instructions.save(InstructionActivation.of(
                Sessions.requireTenant(), null, Sessions.require().userId(), clock.instant()));
    }

    /** The version answers use, for the AI service answering a member. */
    @PreAuthorize("hasAuthority('ASK')")
    @Transactional(readOnly = true)
    public Optional<ActiveInstructions> active() {
        Sessions.requireTenant();
        return instructions.activations(1).stream()
                .findFirst()
                .flatMap(InstructionActivation::instructionsId)
                .flatMap(instructions::find)
                .map(v -> new ActiveInstructions(v.version(), v.systemPrompt(), v.answerFormat()));
    }

    public record History(
            Optional<UUID> activeId,
            List<AnswerInstructions> versions,
            List<InstructionActivation> activations,
            Map<UUID, String> names) {}
}
