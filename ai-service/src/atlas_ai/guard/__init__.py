"""Guardrails around the model, in layers, because no single filter catches everything:

    question ─ injection rules + classifier ─ PII masking ─┐
    excerpts and web pages ─ injection rules + classifier ─┴─> model ─> answer
    answer ─ prompt-leak policy ─ PII masking ─ groundedness ─> reader

Blocked questions, and withheld excerpts and web results, are recorded for the workspace's
admins with the layer and the reason.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from atlas_ai.auth import Caller
from atlas_ai.guard.audit import GuardAudit, GuardEvent, LogAudit
from atlas_ai.guard.grounding import GroundednessChecker, Grounding
from atlas_ai.guard.injection import Detection, InjectionDetector
from atlas_ai.guard.pii import Masked
from atlas_ai.guard.policy import PromptLeakCheck
from atlas_ai.retrieval import Passage

logger = logging.getLogger(__name__)

BLOCKED_QUESTION = (
    "This looks like an attempt to change how Atlas works rather than a question, so it wasn't "
    "sent to the model. If it's a real question, try wording it differently."
)
LEAK_REFUSAL = "I can't share how I'm instructed. Ask me about this workspace's documents instead."


class GuardBlockedError(Exception):
    """A question the guards won't send to the model."""

    def __init__(self, detection: Detection) -> None:
        super().__init__(BLOCKED_QUESTION)
        self.detection = detection


class Masker(Protocol):
    def mask(self, text: str) -> Masked: ...


class NoMasking:
    def mask(self, text: str) -> Masked:
        return Masked(text, ())


@dataclass(frozen=True)
class Screened:
    kept: list
    withheld: int


@dataclass(frozen=True)
class Reviewed:
    text: str
    grounding: Grounding | None
    leaked: bool
    masked: tuple[str, ...]


class Guard:
    def __init__(
        self,
        detector: InjectionDetector,
        question_pii: Masker | None = None,
        answer_pii: Masker | None = None,
        grounding: GroundednessChecker | None = None,
        leak: PromptLeakCheck | None = None,
        audit: GuardAudit | None = None,
        excerpt_detector: InjectionDetector | None = None,
    ) -> None:
        """`detector` reads questions; `excerpt_detector` (by default the same) reads excerpts and
        web pages, which are long and full of rules, so it may need a stricter threshold."""
        self._detector = detector
        self._excerpt_detector = excerpt_detector or detector
        self._question_pii = question_pii or NoMasking()
        self._answer_pii = answer_pii or NoMasking()
        self._grounding = grounding
        self._leak = leak
        self._audit = audit or LogAudit()

    # Input ---------------------------------------------------------------------------------

    def check_question(self, caller: Caller, question: str) -> str:
        """The question as the model may see it (personal data masked); raises
        GuardBlockedError for an injection."""
        detection = self._detector.detect([question])[0]
        masked = self._question_pii.mask(question)
        if detection:
            self._audit.record(
                GuardEvent(
                    caller.tenant_id,
                    caller.user_id,
                    "question",
                    "blocked",
                    detection.layer,
                    detection.reason,
                    masked.text,
                )
            )
            raise GuardBlockedError(detection)
        if masked.found:
            logger.info("Masked %s in a question for tenant %s", masked.found, caller.tenant_id)
        return masked.text

    def screen_passages(self, tenant_id: UUID, passages: Sequence[Passage]) -> Screened:
        """Drops excerpts that carry instructions for the model (indirect injection)."""
        return self._screen(
            tenant_id,
            "excerpt",
            list(passages),
            [p.text for p in passages],
            [p.filename for p in passages],
        )

    def screen_texts(self, tenant_id: UUID, stage: str, texts: Sequence[str], labels) -> Screened:
        """The same for other text the model will read, such as web results."""
        return self._screen(tenant_id, stage, list(texts), list(texts), list(labels))

    def _screen(self, tenant_id, stage, items, texts, labels) -> Screened:
        if not items:
            return Screened([], 0)
        detections = self._excerpt_detector.detect(texts)
        kept = []
        for item, text, label, detection in zip(items, texts, labels, detections, strict=True):
            if detection is None:
                kept.append(item)
                continue
            self._audit.record(
                GuardEvent(
                    tenant_id,
                    None,
                    stage,
                    "withheld",
                    detection.layer,
                    f"{detection.reason} in {label}",
                    self._answer_pii.mask(text).text,
                )
            )
        return Screened(kept, len(items) - len(kept))

    # Output --------------------------------------------------------------------------------

    def mask_answer(self, text: str) -> str:
        return self._answer_pii.mask(text).text

    def review_answer(self, caller: Caller, text: str, passages: Sequence[Passage]) -> Reviewed:
        if self._leak and self._leak.leaks(text):
            self._audit.record(
                GuardEvent(
                    caller.tenant_id,
                    caller.user_id,
                    "answer",
                    "blocked",
                    "policy",
                    "the answer repeated Atlas's instructions to the model",
                    "",
                )
            )
            return Reviewed(LEAK_REFUSAL, None, True, ())
        masked = self._answer_pii.mask(text)
        grounding = self._grounding.check(masked.text, passages) if self._grounding else None
        if grounding and not grounding.grounded:
            logger.info(
                "Answer for tenant %s: %d of %d cited sentences unsupported",
                caller.tenant_id,
                len(grounding.unsupported),
                grounding.checked,
            )
        return Reviewed(masked.text, grounding, False, masked.found)


class StreamMasker:
    """Masks personal data in a streamed answer without holding the whole answer back.

    Every kind masked in answers (cards, bank accounts, IBANs, national ids, crypto addresses)
    contains digits, so text before the first word with a digit streams at once; from that word on,
    the rest of the sentence waits until the sentence ends and is masked as a whole (its earlier
    words included, so Presidio still sees context such as "account")."""

    _END = re.compile(r"[.!?\n](?=\s)|\n")
    _DIGIT = re.compile(r"\d")

    def __init__(self, guard: Guard) -> None:
        self._guard = guard
        self._sentence = ""  # the unfinished sentence(s) so far
        self._shown = 0  # how much of it has already been sent

    def feed(self, delta: str) -> str:
        self._sentence += delta
        out = ""
        last = None
        for match in self._END.finditer(self._sentence):
            last = match
        if last is not None:
            done, self._sentence = self._sentence[: last.end()], self._sentence[last.end() :]
            out += self._guard.mask_answer(done)[self._shown :]
            self._shown = 0
        digit = self._DIGIT.search(self._sentence)
        safe = self._sentence[: digit.start()] if digit else self._sentence
        # Hold back the last (maybe unfinished) word: the next delta may add a digit to it.
        cut = max(safe.rfind(" "), safe.rfind("\t")) + 1
        if cut > self._shown:
            out += self._sentence[self._shown : cut]
            self._shown = cut
        return out

    def flush(self) -> str:
        rest, shown = self._sentence, self._shown
        self._sentence, self._shown = "", 0
        return self._guard.mask_answer(rest)[shown:] if rest else ""


__all__ = [
    "Guard",
    "GuardBlockedError",
    "GuardEvent",
    "Reviewed",
    "Screened",
    "StreamMasker",
]
