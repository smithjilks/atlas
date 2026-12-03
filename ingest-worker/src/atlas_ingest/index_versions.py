"""Versions of the search index, switched blue-green with Qdrant aliases.

Each version is its own collection (``atlas_chunks_v1``, ``atlas_chunks_v2``, ...) that records
in its metadata which embedding model its dense vectors came from. Three aliases point at them:

- ``atlas_chunks``: the live version, the one searches use;
- ``atlas_chunks_next``: a version being built by a reindex, written to alongside the live one
  so documents uploaded meanwhile reach it too;
- ``atlas_chunks_previous``: the version before the last switch, kept for rollback, and kept
  current: uploads are written to it too, so rolling back loses no document. Retire it once the
  new version has proved itself, to stop paying for that.

Switching changes aliases only, in one atomic request, so a search sees either the old version
or the new one, never neither; rolling back is the same switch the other way.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from qdrant_client import QdrantClient, models

from atlas_ingest.embeddings import Embedder
from atlas_ingest.index import ChunkIndex, QdrantChunkIndex

logger = logging.getLogger(__name__)

MODEL_KEY = "embedding_model"
_COPY_BATCH = 256


class IndexVersionError(RuntimeError):
    """The aliases aren't in the state the operation needs."""


@dataclass(frozen=True)
class IndexVersion:
    collection: str
    embedding_model: str


class IndexVersions:
    def __init__(self, client: QdrantClient, alias: str, default_model: str) -> None:
        self._client = client
        self.alias = alias
        self.next_alias = f"{alias}_next"
        self.previous_alias = f"{alias}_previous"
        # The model of a collection created before versions recorded theirs.
        self._default_model = default_model

    def live(self) -> IndexVersion | None:
        return self._version(self.alias)

    def next(self) -> IndexVersion | None:
        return self._version(self.next_alias)

    def previous(self) -> IndexVersion | None:
        return self._version(self.previous_alias)

    def version(self, collection: str) -> IndexVersion:
        metadata = self._client.get_collection(collection).config.metadata or {}
        return IndexVersion(collection, str(metadata.get(MODEL_KEY, self._default_model)))

    def collections(self) -> list[str]:
        """Every version's collection, oldest first."""
        pattern = re.compile(rf"^{re.escape(self.alias)}_v(\d+)$")
        found = [
            (int(m.group(1)), c.name)
            for c in self._client.get_collections().collections
            if (m := pattern.match(c.name))
        ]
        return [name for _, name in sorted(found)]

    def bootstrap(self, dimension: int) -> IndexVersion:
        """Makes sure a live version exists, creating the first one if needed. A collection
        created under the alias's name before versions existed is copied into the first version,
        then replaced by the alias."""
        if (live := self.live()) is not None:
            return live
        legacy = self._client.collection_exists(self.alias)
        first = self._create(self._default_model, dimension)
        if legacy:
            copied = self._copy_points(self.alias, first.collection)
            self._client.delete_collection(self.alias)
            logger.info("Moved %d points from %s into %s", copied, self.alias, first.collection)
        self._point(self.alias, first.collection)
        return first

    def start(self, model: str, dimension: int) -> IndexVersion:
        """Creates an empty version for ``model`` and makes it the next one, so indexing starts
        writing to it alongside the live version."""
        if self.next() is not None:
            raise IndexVersionError(
                f"{self.next_alias} already exists: promote it or abandon it first"
            )
        version = self._create(model, dimension)
        self._point(self.next_alias, version.collection)
        logger.info("Started %s with %s", version.collection, model)
        return version

    def promote(self) -> IndexVersion:
        """The next version goes live; the live one becomes the previous one."""
        target, live = self.next(), self.live()
        if target is None or live is None:
            raise IndexVersionError(f"Nothing to promote: {self.next_alias} doesn't exist")
        self._client.update_collection_aliases(
            change_aliases_operations=[
                *self._repoint(self.alias, target.collection),
                *self._repoint(self.previous_alias, live.collection),
                models.DeleteAliasOperation(
                    delete_alias=models.DeleteAlias(alias_name=self.next_alias)
                ),
            ]
        )
        logger.info("%s now serves %s (was %s)", self.alias, target.collection, live.collection)
        return target

    def rollback(self) -> IndexVersion:
        """The previous version goes live again; the one it replaces becomes the previous one,
        so a rollback can itself be undone."""
        target, live = self.previous(), self.live()
        if target is None or live is None:
            raise IndexVersionError(f"Nothing to roll back to: {self.previous_alias} doesn't exist")
        if self.next() is not None:
            raise IndexVersionError(f"Abandon {self.next_alias} before rolling back")
        self._client.update_collection_aliases(
            change_aliases_operations=[
                *self._repoint(self.alias, target.collection),
                *self._repoint(self.previous_alias, live.collection),
            ]
        )
        logger.info("%s rolled back to %s (was %s)", self.alias, target.collection, live.collection)
        return target

    def abandon(self) -> None:
        """Drops the next version, alias and collection."""
        self._remove(self.next_alias)

    def retire(self) -> None:
        """Drops the previous version, alias and collection: no rollback after this."""
        if self.next() is not None:
            raise IndexVersionError(f"Promote or abandon {self.next_alias} first")
        self._remove(self.previous_alias)

    def _remove(self, alias: str) -> None:
        target = self._version(alias)
        if target is None:
            return
        self._client.update_collection_aliases(
            change_aliases_operations=[
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))
            ]
        )
        self._client.delete_collection(target.collection)
        logger.info("Dropped %s (was %s)", target.collection, alias)

    def drop(self, collection: str) -> None:
        """Deletes a version no alias points at."""
        in_use = {a.collection_name for a in self._client.get_aliases().aliases}
        if collection in in_use:
            raise IndexVersionError(f"{collection} is in use; switch away from it first")
        self._client.delete_collection(collection)

    def _version(self, alias: str) -> IndexVersion | None:
        for item in self._client.get_aliases().aliases:
            if item.alias_name == alias:
                return self.version(item.collection_name)
        return None

    def _create(self, model: str, dimension: int) -> IndexVersion:
        numbers = [int(name.rsplit("_v", 1)[1]) for name in self.collections()]
        name = f"{self.alias}_v{max(numbers, default=0) + 1}"
        QdrantChunkIndex(self._client, name, dimension).ensure_collection({MODEL_KEY: model})
        return IndexVersion(name, model)

    def _point(self, alias: str, collection: str) -> None:
        self._client.update_collection_aliases(
            change_aliases_operations=self._repoint(alias, collection)
        )

    def _repoint(self, alias: str, collection: str) -> list:
        operations: list = []
        if any(a.alias_name == alias for a in self._client.get_aliases().aliases):
            operations.append(
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))
            )
        operations.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(collection_name=collection, alias_name=alias)
            )
        )
        return operations

    def _copy_points(self, source: str, target: str) -> int:
        copied, offset = 0, None
        while True:
            points, offset = self._client.scroll(
                source, limit=_COPY_BATCH, offset=offset, with_payload=True, with_vectors=True
            )
            if points:
                self._client.upsert(
                    target,
                    points=[
                        models.PointStruct(id=p.id, vector=p.vector, payload=p.payload)
                        for p in points
                    ],
                    wait=True,
                )
                copied += len(points)
            if offset is None:
                return copied


@dataclass(frozen=True)
class IndexTarget:
    """One collection to write to, and the model its dense vectors come from."""

    index: ChunkIndex
    embedder: Embedder


class IndexTargets(Protocol):
    def targets(self) -> list[IndexTarget]: ...


class AliasTargets:
    """Where a document's chunks go: the live version, the next one while a reindex runs, and
    the previous one until it is retired. Looked up per document, so a version started or
    promoted meanwhile is picked up."""

    def __init__(
        self,
        client: QdrantClient,
        versions: IndexVersions,
        embedder_for: Callable[[str], Embedder],
    ) -> None:
        self._client = client
        self._versions = versions
        self._embedder_for = embedder_for

    def targets(self) -> list[IndexTarget]:
        found = {
            v.collection: v
            for v in (self._versions.live(), self._versions.next(), self._versions.previous())
            if v is not None
        }
        targets = []
        for version in found.values():
            embedder = self._embedder_for(version.embedding_model)
            index = QdrantChunkIndex(self._client, version.collection, embedder.dimension)
            targets.append(IndexTarget(index, embedder))
        return targets


class FixedTargets:
    """Always the same collections: for tests and the evaluation harness."""

    def __init__(self, *targets: IndexTarget) -> None:
        self._targets = list(targets)

    def targets(self) -> list[IndexTarget]:
        return list(self._targets)


class EmbedderCache:
    """One loaded embedder per model, shared by every version that uses it."""

    def __init__(self, factory: Callable[[str], Embedder]) -> None:
        self._factory = factory
        self._loaded: dict[str, Embedder] = {}

    def __call__(self, model: str) -> Embedder:
        if model not in self._loaded:
            self._loaded[model] = self._factory(model)
        return self._loaded[model]
