"""Checking that an answer says what its sources say.

Each sentence that cites excerpts is checked against them with a natural-language-inference
model (premise: the excerpt, hypothesis: the sentence): supported when some cited excerpt entails
it, contradicted when none does and one contradicts it. Sentences without a citation aren't
checked; the prompt asks for a citation after every sentence that uses an excerpt, and "I don't
know" needs none.

The result is shown to the reader, not used to hide the answer: an NLI model misses paraphrase
and arithmetic often enough that withholding answers would do more harm than flagging them.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from atlas_ai.retrieval import Passage

_MARKERS = re.compile(r"\[(\d+)\]")
_MARKER_WITH_SPACE = re.compile(r"\s*\[\d+\]")
# Sentence ends: punctuation (after any citation markers) followed by space, or line breaks.
_SENTENCE_END = re.compile(r"(?<=[.!?])(?:\s*\[\d+\])*\s+|\n+")


class EntailmentModel(Protocol):
    def predict(self, pairs: Sequence[tuple[str, str]]) -> list[tuple[float, float]]:
        """(entailment, contradiction) probabilities for each (premise, hypothesis)."""
        ...


@dataclass(frozen=True)
class Grounding:
    checked: int  # sentences with citations
    supported: int
    # The sentences no cited excerpt supports, and those an excerpt contradicts (a subset).
    unsupported: list[str] = field(default_factory=list)
    contradicted: list[str] = field(default_factory=list)

    @property
    def grounded(self) -> bool:
        return not self.unsupported

    @classmethod
    def from_json(cls, data: dict) -> "Grounding":
        return cls(data["checked"], data["supported"], data["unsupported"], data["contradicted"])

    def to_json(self) -> dict:
        return {
            "checked": self.checked,
            "supported": self.supported,
            "unsupported": self.unsupported,
            "contradicted": self.contradicted,
        }


class NliEntailment:
    """A cross-encoder trained on NLI (labels: contradiction, entailment, neutral), on CPU."""

    def __init__(self, model_name: str, max_length: int = 512) -> None:
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name, device="cpu", max_length=max_length)
        labels = {v.lower(): int(k) for k, v in self._model.config.id2label.items()}
        self._entailment, self._contradiction = labels["entailment"], labels["contradiction"]

    def predict(self, pairs: Sequence[tuple[str, str]]) -> list[tuple[float, float]]:
        if not pairs:
            return []
        scores = self._model.predict(list(pairs), apply_softmax=True, batch_size=16)
        return [(float(s[self._entailment]), float(s[self._contradiction])) for s in scores]


class GroundednessChecker:
    def __init__(self, model: EntailmentModel, threshold: float = 0.5) -> None:
        self._model = model
        self._threshold = threshold

    def check(self, answer: str, passages: Sequence[Passage]) -> Grounding:
        claims: list[tuple[str, list[int]]] = []
        for sentence in sentences(answer):
            numbers = [int(n) for n in _MARKERS.findall(sentence)]
            cited = [n for n in dict.fromkeys(numbers) if 1 <= n <= len(passages)]
            text = _MARKER_WITH_SPACE.sub("", sentence).strip()
            if cited and len(text.split()) >= 3:
                claims.append((text, cited))
        pairs = [(_premise(passages[n - 1]), text) for text, cited in claims for n in cited]
        scores = iter(self._model.predict(pairs))
        unsupported, contradicted = [], []
        for text, cited in claims:
            results = [next(scores) for _ in cited]
            if max(e for e, _ in results) >= self._threshold:
                continue
            unsupported.append(text)
            if max(c for _, c in results) >= self._threshold:
                contradicted.append(text)
        return Grounding(len(claims), len(claims) - len(unsupported), unsupported, contradicted)


def sentences(text: str) -> list[str]:
    """The text's sentences, each keeping the citation markers that follow it."""
    parts, start = [], 0
    for match in _SENTENCE_END.finditer(text):
        end = match.end()
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        start = end
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _premise(passage: Passage) -> str:
    # The matched chunk is what the model read most closely; fall back to the section.
    return (passage.matched_text or passage.text).strip()
