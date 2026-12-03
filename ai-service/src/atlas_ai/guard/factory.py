"""Builds the guard from settings. Kept apart from the guard itself so that importing it doesn't
load models: tests assemble guards from stand-ins."""

from atlas_ai.config import Settings
from atlas_ai.guard import Guard
from atlas_ai.guard.audit import GuardAudit
from atlas_ai.guard.grounding import GroundednessChecker, NliEntailment
from atlas_ai.guard.injection import (
    ClassifierDetector,
    InjectionDetector,
    LayeredDetector,
    RuleDetector,
)
from atlas_ai.guard.pii import INPUT_ENTITIES, OUTPUT_ENTITIES, PiiMasker
from atlas_ai.guard.policy import PromptLeakCheck


def system_prompts() -> list[str]:
    from atlas_ai.agent.graph import SYSTEM_PROMPT as AGENT_PROMPT
    from atlas_ai.prompting import SYSTEM_PROMPT

    return [SYSTEM_PROMPT, AGENT_PROMPT]


def build_guard(settings: Settings, audit: GuardAudit) -> Guard:
    rules = RuleDetector()
    questions: list[InjectionDetector] = [rules]
    excerpts: list[InjectionDetector] = [rules]
    if settings.guard_injection_model:
        classifier = ClassifierDetector(
            settings.guard_injection_model, settings.guard_injection_threshold
        )
        questions.append(classifier)
        excerpts.append(classifier.at(settings.guard_excerpt_injection_threshold))
    grounding = (
        GroundednessChecker(
            NliEntailment(settings.guard_nli_model), settings.guard_grounding_threshold
        )
        if settings.guard_nli_model
        else None
    )
    return Guard(
        LayeredDetector(questions),
        PiiMasker(INPUT_ENTITIES) if settings.guard_pii else None,
        PiiMasker(OUTPUT_ENTITIES) if settings.guard_pii else None,
        grounding,
        PromptLeakCheck(system_prompts()),
        audit,
        LayeredDetector(excerpts),
    )
