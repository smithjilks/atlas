"""Entity resolution: deciding when two names are one entity, so documents that name it
differently still meet in the graph.

Two steps:

1. The normalised name: lower case, punctuation and leading articles dropped, the last word made
   singular, a trailing "team" or "department" dropped. "The People Team" and "people" are one
   entity; so are "on-call engineers" and "On call engineer".
2. Names that still differ are compared by embedding, within one entity type: "HR portal" and
   "human resources portal" (cosine 0.95) are one entity. The threshold comes from pairs in the
   evaluation corpus: 0.94 keeps "primary on-call engineer" apart from "secondary on-call
   engineer" (0.93) while joining true paraphrases (0.95 and up).

The AI service normalises the words of a question the same way to find the entities it names, so
the two must stay in step.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from typing import Protocol

from atlas_ingest.embeddings import Embedder

SIMILARITY = 0.94
_ARTICLES = {"the", "a", "an", "your", "our", "their", "its"}
_SUFFIXES = {"team", "department"}
_NOT_PLURAL = ("ss", "us", "is", "ics")


def normalise(name: str) -> str:
    words = re.sub(r"[^0-9a-z]+", " ", name.lower().replace("'s ", " ")).split()
    while words and words[0] in _ARTICLES:
        words = words[1:]
    if len(words) > 1 and words[-1] in _SUFFIXES:
        words = words[:-1]
    if words:
        words[-1] = singular(words[-1])
    return " ".join(words)


def singular(word: str) -> str:
    if len(word) <= 3 or not word.endswith("s") or word.endswith(_NOT_PLURAL):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1]


class KnownEntities(Protocol):
    """A tenant's entities already in the graph."""

    def existing(self, tenant_id: uuid.UUID, keys: Iterable[str]) -> set[str]: ...

    def closest(
        self, tenant_id: uuid.UUID, type: str, vector: Sequence[float], min_similarity: float
    ) -> str | None:
        """The key of the most similar entity of that type, if any is similar enough."""
        ...


class Resolution:
    def __init__(self, keys: dict[str, str], vectors: dict[str, list[float]]) -> None:
        self.keys = keys  # entity name -> key
        self.vectors = vectors  # key -> embedding of the name it was first seen with


class EntityResolver:
    def __init__(
        self, embedder: Embedder, known: KnownEntities, similarity: float = SIMILARITY
    ) -> None:
        self._embedder = embedder
        self._known = known
        self._similarity = similarity

    def resolve(self, tenant_id: uuid.UUID, entities: Sequence[tuple[str, str]]) -> Resolution:
        """entities are (name, type) pairs; returns each name's key, and the vectors of keys that
        are new to the graph."""
        first: dict[str, tuple[str, str]] = {}  # normalised name -> (name, type) first seen
        for name, kind in entities:
            first.setdefault(normalise(name) or name.lower(), (name, kind))
        existing = self._known.existing(tenant_id, first)
        new = [n for n in first if n not in existing]
        vectors = dict(
            zip(new, self._embedder.embed_documents([first[n][0] for n in new]), strict=True)
        )
        merged: dict[str, str] = {n: n for n in existing}
        accepted: list[str] = []  # new keys that stay their own entity
        for key in new:
            kind, vector = first[key][1], vectors[key]
            match = self._known.closest(tenant_id, kind, vector, self._similarity) or next(
                (
                    other
                    for other in accepted
                    if first[other][1] == kind
                    and _cosine(vector, vectors[other]) >= self._similarity
                ),
                None,
            )
            merged[key] = match or key
            if match is None:
                accepted.append(key)
        names = {name: merged[normalise(name) or name.lower()] for name, _ in entities}
        return Resolution(names, {k: vectors[k] for k in accepted})


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    # The embedder normalises its vectors, so the dot product is the cosine.
    return sum(x * y for x, y in zip(a, b, strict=True))
