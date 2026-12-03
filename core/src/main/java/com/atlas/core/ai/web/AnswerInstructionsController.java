package com.atlas.core.ai.web;

import com.atlas.core.ai.application.AnswerInstructionsService;
import com.atlas.core.ai.application.AnswerInstructionsService.History;
import com.atlas.core.ai.domain.AnswerInstructions;
import com.atlas.core.ai.domain.InstructionActivation;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Collectors;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Admins write, activate and roll back the workspace's answer instructions. */
@RestController
@RequestMapping("/api/answer-instructions")
class AnswerInstructionsController {

    private final AnswerInstructionsService instructions;

    AnswerInstructionsController(AnswerInstructionsService instructions) {
        this.instructions = instructions;
    }

    @GetMapping
    HistoryResponse history() {
        return HistoryResponse.of(instructions.history());
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    HistoryResponse write(@RequestBody WriteRequest request) {
        instructions.write(
                request.systemPrompt(),
                request.answerFormat(),
                request.note(),
                Boolean.TRUE.equals(request.activate()));
        return HistoryResponse.of(instructions.history());
    }

    @PostMapping("/{id}/activate")
    HistoryResponse activate(@PathVariable UUID id) {
        instructions.activate(id);
        return HistoryResponse.of(instructions.history());
    }

    @PostMapping("/off")
    HistoryResponse turnOff() {
        instructions.turnOff();
        return HistoryResponse.of(instructions.history());
    }

    /** {@code activate} (default false) puts the new version into use at once. */
    record WriteRequest(String systemPrompt, String answerFormat, String note, Boolean activate) {}

    record Person(UUID id, String name) {

        static Person of(UUID id, Map<UUID, String> names) {
            return id == null ? null : new Person(id, names.getOrDefault(id, "Former member"));
        }
    }

    record VersionResponse(
            UUID id,
            int version,
            String systemPrompt,
            String answerFormat,
            String note,
            Person createdBy,
            Instant createdAt) {

        static VersionResponse of(AnswerInstructions v, Map<UUID, String> names) {
            return new VersionResponse(
                    v.id(),
                    v.version(),
                    v.systemPrompt(),
                    v.answerFormat(),
                    v.note(),
                    Person.of(v.createdBy(), names),
                    v.createdAt());
        }
    }

    /** {@code versionId} null: the instructions were turned off. */
    record ActivationResponse(UUID versionId, Integer version, Person activatedBy, Instant activatedAt) {

        static ActivationResponse of(
                InstructionActivation a, Map<UUID, Integer> versionNumbers, Map<UUID, String> names) {
            var id = a.instructionsId().orElse(null);
            return new ActivationResponse(
                    id, id == null ? null : versionNumbers.get(id), Person.of(a.activatedBy(), names), a.activatedAt());
        }
    }

    record HistoryResponse(UUID activeId, List<VersionResponse> versions, List<ActivationResponse> activations) {

        static HistoryResponse of(History history) {
            var numbers = history.versions().stream()
                    .collect(Collectors.toMap(AnswerInstructions::id, AnswerInstructions::version));
            return new HistoryResponse(
                    history.activeId().orElse(null),
                    history.versions().stream()
                            .map(v -> VersionResponse.of(v, history.names()))
                            .toList(),
                    history.activations().stream()
                            .map(a -> ActivationResponse.of(a, numbers, history.names()))
                            .toList());
        }
    }
}
