"""A semantic answer cache: a question asked again, worded the same or nearly, gets the earlier
answer without retrieval or a model call.

Entries live in Redis vector sets (Redis 8), one per workspace, settings and corpus version:
- the settings part (model, fast model, instructions version) means an answer is only reused for
  the setup that produced it;
- the corpus version is bumped by the ingest worker whenever it indexes a document, so a new or
  changed document makes every earlier answer unreachable at once (they expire on their own).
The similarity threshold is strict (cosine 0.95): on the golden questions no two different
questions come that close, so a hit is a repeat, not a guess.
"""

import hashlib
import json
import logging
from typing import Protocol
from uuid import UUID

from atlas_ai.citations import Citation
from atlas_ai.guard.grounding import Grounding
from atlas_ai.model_access import ModelAccess

logger = logging.getLogger(__name__)

CORPUS_VERSION_KEY = "atlas:corpus:{tenant_id}"


class Embedder(Protocol):
    def embed(self, question: str) -> list[float]: ...


class CachedAnswer:
    def __init__(
        self,
        text: str,
        citations: list[Citation],
        model: str | None,
        provider: str | None,
        grounding: Grounding | None,
    ) -> None:
        self.text, self.citations, self.model = text, citations, model
        self.provider, self.grounding = provider, grounding

    def to_json(self) -> str:
        return json.dumps(
            {
                "text": self.text,
                "citations": [c.to_json() for c in self.citations],
                "model": self.model,
                "provider": self.provider,
                "grounding": self.grounding.to_json() if self.grounding else None,
            }
        )

    @classmethod
    def from_json(cls, raw: str | bytes) -> "CachedAnswer":
        body = json.loads(raw)
        return cls(
            body["text"],
            [
                Citation(
                    c["number"],
                    c["documentId"],
                    c["filename"],
                    tuple(c["headingPath"]),
                    tuple(c["pages"]),
                    c["snippet"],
                )
                for c in body["citations"]
            ],
            body["model"],
            body["provider"],
            Grounding.from_json(body["grounding"]) if body["grounding"] else None,
        )


class AnswerCache(Protocol):
    def lookup(
        self, tenant_id: UUID, access: ModelAccess, question: str
    ) -> CachedAnswer | None: ...

    def store(
        self, tenant_id: UUID, access: ModelAccess, question: str, answer: CachedAnswer
    ) -> None: ...


def scope(access: ModelAccess) -> str:
    """What an answer depends on besides the question and the documents."""
    instructions = access.instructions.version if access.instructions else 0
    parts = f"{access.provider.value}|{access.model}|{access.fast_model}|{instructions}"
    return hashlib.sha256(parts.encode()).hexdigest()[:16]


class RedisAnswerCache:
    def __init__(
        self,
        redis,  # redis.Redis
        embedder: Embedder,
        threshold: float = 0.95,
        ttl_seconds: int = 24 * 3600,
        max_entries: int = 5000,
    ) -> None:
        self._redis = redis
        self._embedder = embedder
        # Redis reports (1 + cosine) / 2.
        self._min_score = (1 + threshold) / 2
        self._ttl = ttl_seconds
        self._max_entries = max_entries

    def lookup(self, tenant_id: UUID, access: ModelAccess, question: str) -> CachedAnswer | None:
        try:
            key = self._key(tenant_id, access)
            vector = self._embedder.embed(_normalised(question))
            found = self._redis.execute_command(
                "VSIM", key, "VALUES", len(vector), *vector, "WITHSCORES", "COUNT", 1
            )
            if not found:
                return None
            (entry, score), *_ = _pairs(found)
            if score < self._min_score:
                return None
            raw = self._redis.get(f"{key}:{entry}")
            return CachedAnswer.from_json(raw) if raw else None
        except Exception:
            # The cache is an optimisation: if Redis is down, answer as usual.
            logger.exception("Answer cache lookup failed")
            return None

    def store(
        self, tenant_id: UUID, access: ModelAccess, question: str, answer: CachedAnswer
    ) -> None:
        try:
            key = self._key(tenant_id, access)
            vector = self._embedder.embed(_normalised(question))
            entry = hashlib.sha256(_normalised(question).encode()).hexdigest()[:24]
            if (self._redis.execute_command("VCARD", key) or 0) >= self._max_entries:
                self._redis.delete(key)
            pipe = self._redis.pipeline()
            pipe.set(f"{key}:{entry}", answer.to_json(), ex=self._ttl)
            pipe.execute_command("VADD", key, "VALUES", len(vector), *vector, entry, "NOQUANT")
            pipe.expire(key, self._ttl)
            pipe.execute()
        except Exception:
            logger.exception("Answer cache store failed")

    def _key(self, tenant_id: UUID, access: ModelAccess) -> str:
        version = self._redis.get(CORPUS_VERSION_KEY.format(tenant_id=tenant_id)) or b"0"
        return f"atlas:answers:{tenant_id}:{scope(access)}:v{int(version)}"


def _normalised(question: str) -> str:
    return " ".join(question.split()).strip().lower()


def _pairs(found) -> list[tuple[str, float]]:
    """VSIM WITHSCORES comes back as a dict (RESP3) or a flat list (RESP2)."""
    if isinstance(found, dict):
        items = list(found.items())
    else:
        items = list(zip(found[::2], found[1::2], strict=True))
    return [
        (k.decode() if isinstance(k, bytes) else str(k), float(v))
        for k, v in sorted(items, key=lambda kv: -float(kv[1]))
    ]
