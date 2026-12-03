"""Telling the AI service a workspace's documents changed, so it stops reusing cached answers."""

import logging
from typing import Protocol
from uuid import UUID

logger = logging.getLogger(__name__)

# Shared with the AI service's answer cache, whose keys include this number.
CORPUS_VERSION_KEY = "atlas:corpus:{tenant_id}"


class CorpusVersions(Protocol):
    def bump(self, tenant_id: UUID) -> None: ...


class RedisCorpusVersions:
    def __init__(self, redis) -> None:  # redis.Redis
        self._redis = redis

    def bump(self, tenant_id: UUID) -> None:
        try:
            self._redis.incr(CORPUS_VERSION_KEY.format(tenant_id=tenant_id))
        except Exception:
            # Cached answers then live until they expire (a day at most); indexing still counts.
            logger.exception("Couldn't invalidate cached answers for tenant %s", tenant_id)
