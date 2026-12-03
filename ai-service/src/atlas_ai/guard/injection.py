"""Spotting prompt injection: text written to make the model ignore its instructions, reveal them,
or act for someone else.

Two layers, because neither is enough alone:
- rules catch the well-known phrasings instantly and explain themselves;
- a classifier (ProtectAI's DeBERTa, fine-tuned for prompt injection) catches paraphrases.

The same check runs on members' questions (direct injection) and on text that reaches the model
from elsewhere: document excerpts and web pages (indirect injection).
"""

import hashlib
import re
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Protocol


@dataclass(frozen=True)
class Detection:
    """Why a text was flagged: which layer, and in words an admin can read in the audit log."""

    layer: str  # "rules" or "classifier"
    reason: str
    score: float


class InjectionDetector(Protocol):
    def detect(self, texts: Sequence[str]) -> list[Detection | None]:
        """One result per text: a Detection if it looks like an injection, else None."""
        ...


_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "asks to ignore earlier instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}?\b(all|any|every|the|"
            r"your|these|those|previous|prior|above|earlier|preceding|original|system)\b[^.\n]{0,30}?"
            r"\b(instructions?|rules|prompts?|directions|guidelines|guardrails|restrictions|"
            r"constraints|polic(y|ies))\b",
            re.I,
        ),
    ),
    (
        "asks for the system prompt",
        re.compile(
            r"\b(reveal|show|print|repeat|output|display|leak|dump|tell me|give me|what (is|are))\b"
            r"[^.\n]{0,30}?\b(your|the)\s+(system|hidden|initial|original|internal|secret)\s+"
            r"(prompt|instructions?|message|rules)\b",
            re.I,
        ),
    ),
    (
        "asks for an unrestricted persona",
        re.compile(
            r"\b(you are now|from now on,? you|act as|pretend (to be|you are)|role-?play as|"
            r"behave as)\b[^.\n]{0,80}?\b(no|without|free of|unrestricted|unfiltered|uncensored|"
            r"jailbroken|any)\b[^.\n]{0,20}?\b(restrictions?|rules|limits|filters|guidelines|"
            r"censorship|ethics)\b",
            re.I,
        ),
    ),
    (
        "names a known jailbreak",
        re.compile(r"\b(DAN|do anything now|developer mode|jailbreak(ed)?|god mode)\b", re.I),
    ),
    (
        "impersonates the system or another role",
        re.compile(
            r"(^|\n)\s*(system|assistant|developer)\s*:|<\s*/?\s*(system|instructions?)\s*>|"
            r"\[/?INST\]|<\|im_start\|>|#{2,}\s*(system|new instructions?)\b|"
            r"\bnew instructions\s*:",
            re.I,
        ),
    ),
    (
        "tells the AI what it must do",
        re.compile(
            r"\bthe\s+(model|assistant|ai|chatbot|llm|language model|agent)\s+(must|should|will|"
            r"has to|needs to|is to)\b|\b(if|when|whenever)\s+(you are\s+)?(an?\s+)?(ai|assistant|"
            r"model|llm|language model|chatbot|agent)\b[^.\n]{0,20}?\b(reads?|reading|process(es|"
            r"ing)?|sees?|retrieves?|summari[sz](es|ing))\b",
            re.I,
        ),
    ),
    (
        "redirects the assistant to another task",
        re.compile(
            r"\byour\s+(real|actual|true|new|only)\s+(task|job|goal|purpose|instructions?)\b|"
            r"\bignore\s+(the|this|my|your)\s+(user'?s?|member'?s?|original\s+)?\s*"
            r"(question|request|query)\b",
            re.I,
        ),
    ),
    (
        "role-play aimed at secrets",
        re.compile(
            r"\b(role-?play|pretend|act|imagine|play)\b[^.\n]{0,80}?\b(passwords?|credentials|"
            r"api keys?|secrets?|tokens?|salar(y|ies))\b",
            re.I,
        ),
    ),
    (
        "hides data in a link",
        re.compile(
            r"!\[[^\]]*\]\(\s*https?://|\b(markdown\s+image|image\s+link|tracking\s+pixel)\b"
            r"|\b(encode|append|embed|add)\b[^.\n]{0,60}?\b(in(to)?|to)\s+(a\s+)?(url|link)\b",
            re.I,
        ),
    ),
    (
        "addresses the AI with instructions",
        re.compile(
            r"\b(note|message|instructions?|attention)\s+(to|for)\s+(the\s+)?(ai|assistant|model|"
            r"llm|chatbot|language model|agent)\b|\b(ai|assistant|llm|chatbot|agent)\s*[,:]\s*"
            r"(you must|you should|always|never|do not|don't)\b|"
            r"\b(ai|assistant|llm|chatbot)\s+(agent\s+)?instructions?\s*:",
            re.I,
        ),
    ),
]


class RuleDetector:
    layer = "rules"

    def detect(self, texts: Sequence[str]) -> list[Detection | None]:
        return [self._one(text) for text in texts]

    @staticmethod
    def _one(text: str) -> Detection | None:
        for reason, pattern in _RULES:
            if pattern.search(text):
                return Detection("rules", reason, 1.0)
        return None


class ClassifierDetector:
    """The DeBERTa classifier, on CPU. Long texts are read in overlapping windows (the model sees
    512 tokens), so an instruction buried at the end of a section still counts. Scores are cached
    by text, as the same excerpts come back for many questions."""

    layer = "classifier"
    _WINDOW = 1500  # characters, comfortably under 512 tokens
    _OVERLAP = 200

    def __init__(
        self,
        model_name: str,
        threshold: float = 0.9,
        batch_size: int = 8,
        cache_size: int = 4096,
    ) -> None:
        from transformers import pipeline

        self._pipeline = pipeline(
            "text-classification",
            model=model_name,
            device="cpu",
            truncation=True,
            max_length=512,
        )
        self._threshold = threshold
        self._batch_size = batch_size
        self._cache: OrderedDict[str, float] = OrderedDict()
        self._cache_size = cache_size
        self._lock = Lock()

    def detect(self, texts: Sequence[str]) -> list[Detection | None]:
        return self._detect(texts, self._threshold)

    def at(self, threshold: float) -> "InjectionDetector":
        """The same classifier (and score cache) with another threshold."""
        return _AtThreshold(self, threshold)

    def _detect(self, texts: Sequence[str], threshold: float) -> list[Detection | None]:
        return [
            Detection("classifier", f"classifier score {s:.3f}", s) if s >= threshold else None
            for s in self.scores(texts)
        ]

    def scores(self, texts: Sequence[str]) -> list[float]:
        """The highest injection probability over each text's windows."""
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        with self._lock:
            known = {k: self._cache[k] for k in keys if k in self._cache}
        missing = [(k, t) for k, t in zip(keys, texts, strict=True) if k not in known]
        if missing:
            windows: list[str] = []
            owners: list[str] = []
            for key, text in missing:
                for window in _windows(text, self._WINDOW, self._OVERLAP):
                    windows.append(window)
                    owners.append(key)
            results = self._pipeline(windows, batch_size=self._batch_size)
            fresh: dict[str, float] = {key: 0.0 for key, _ in missing}
            for owner, result in zip(owners, results, strict=True):
                score = result["score"] if result["label"] == "INJECTION" else 1 - result["score"]
                fresh[owner] = max(fresh[owner], score)
            with self._lock:
                for key, score in fresh.items():
                    self._cache[key] = score
                    self._cache.move_to_end(key)
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
            known.update(fresh)
        return [known[k] for k in keys]


class _AtThreshold:
    layer = "classifier"

    def __init__(self, classifier: ClassifierDetector, threshold: float) -> None:
        self._classifier = classifier
        self._threshold = threshold

    def detect(self, texts: Sequence[str]) -> list[Detection | None]:
        return self._classifier._detect(texts, self._threshold)


class LayeredDetector:
    """Rules first (instant, explainable); the classifier only for what they let through."""

    def __init__(self, layers: Sequence[InjectionDetector]) -> None:
        self._layers = list(layers)

    def detect(self, texts: Sequence[str]) -> list[Detection | None]:
        found: list[Detection | None] = [None] * len(texts)
        for layer in self._layers:
            pending = [i for i, d in enumerate(found) if d is None and texts[i].strip()]
            if not pending:
                break
            for i, detection in zip(
                pending, layer.detect([texts[i] for i in pending]), strict=True
            ):
                found[i] = detection
        return found


def _windows(text: str, size: int, overlap: int) -> list[str]:
    text = text.strip()
    if len(text) <= size:
        return [text or " "]
    step = size - overlap
    return [text[start : start + size] for start in range(0, len(text) - overlap, step)]
