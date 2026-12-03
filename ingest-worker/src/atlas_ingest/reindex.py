"""Reindexing with another embedding model, blue-green: build a new index version beside the live
one, check it, then switch searches to it with one alias change, and back if needed.

atlas-reindex status
atlas-reindex build --model /models/atlas-bge-small-ft-1234   # build the next version
atlas-reindex promote                                         # searches use it from now on
atlas-reindex rollback                                        # back to the version before
atlas-reindex abandon                                         # drop an unfinished next version
atlas-reindex retire                                          # drop the previous version
atlas-reindex drop atlas_chunks_v1                            # delete an unused version

Building re-embeds the live version's chunks rather than parsing every document again: the
chunks, their payload and their BM25 weights are copied as they are, and only the dense vector
is computed with the new model. While it runs, the worker writes new uploads to both versions.
A last pass then makes the next version hold exactly the live version's chunks, in case a
document changed while it was being copied.

A fine-tuned model is used only if its model card (written by atlas-train) says it passed its
evaluation; --force skips that check, for models with no card.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from qdrant_client import QdrantClient, models

from atlas_ingest.chunking import embedding_text
from atlas_ingest.config import Settings, get_settings
from atlas_ingest.embeddings import Embedder, SentenceTransformerEmbedder
from atlas_ingest.index import DENSE, SPARSE
from atlas_ingest.index_versions import IndexVersionError, IndexVersions

logger = logging.getLogger(__name__)

MODEL_CARD = "model_card.json"
_BATCH = 64


class ReindexError(RuntimeError):
    pass


def check_model_card(model: str) -> None:
    """Refuses a fine-tuned model whose card says it failed its evaluation, or that has none."""
    card = Path(model) / MODEL_CARD
    if not card.exists():
        raise ReindexError(f"{model} has no {MODEL_CARD}; pass --force to use it anyway")
    if not json.loads(card.read_text()).get("passed"):
        raise ReindexError(f"{model} failed its evaluation (see its README.md)")


class Reindex:
    def __init__(
        self,
        client: QdrantClient,
        versions: IndexVersions,
        embedder_for: Callable[[str], Embedder],
    ) -> None:
        self._client = client
        self._versions = versions
        self._embedder_for = embedder_for

    def build(self, model: str) -> int:
        """Builds (or finishes building) the next version with ``model``; returns its size."""
        live = self._versions.live()
        if live is None:
            raise ReindexError("There's no live index to rebuild")
        embedder = self._embedder_for(model)
        target = self._versions.next()
        if target is None:
            target = self._versions.start(model, embedder.dimension)
        elif target.embedding_model != model:
            raise ReindexError(
                f"{target.collection} is being built with {target.embedding_model}; "
                "abandon it first to use another model"
            )
        copied = self._copy(live.collection, target.collection, embedder, ids=None)
        # Uploads were written to both versions meanwhile, but a document replaced while its old
        # chunks were being copied leaves those behind; and one indexed just before the next
        # version existed may be missing.
        stale = self._ids(target.collection) - self._ids(live.collection)
        if stale:
            self._client.delete(
                target.collection,
                points_selector=models.PointIdsList(points=sorted(stale)),
                wait=True,
            )
        missing = self._ids(live.collection) - self._ids(target.collection)
        if missing:
            copied += self._copy(live.collection, target.collection, embedder, ids=missing)
        size = self._client.count(target.collection, exact=True).count
        logger.info(
            "Built %s: %d chunks embedded with %s (%d removed as stale)",
            target.collection,
            size,
            model,
            len(stale),
        )
        return size

    def promote(self, force: bool = False) -> None:
        live, target = self._versions.live(), self._versions.next()
        if live is None or target is None:
            raise IndexVersionError("Nothing to promote: build a next version first")
        live_size = self._client.count(live.collection, exact=True).count
        target_size = self._client.count(target.collection, exact=True).count
        if live_size != target_size and not force:
            raise ReindexError(
                f"{target.collection} has {target_size} chunks and {live.collection} has "
                f"{live_size}: build again to catch up, or pass --force"
            )
        self._versions.promote()

    def _copy(self, source: str, target: str, embedder: Embedder, ids: set[str] | None) -> int:
        copied, offset = 0, None
        where = (
            models.Filter(must=[models.HasIdCondition(has_id=sorted(ids))])
            if ids is not None
            else None
        )
        while True:
            points, offset = self._client.scroll(
                source,
                scroll_filter=where,
                limit=_BATCH,
                offset=offset,
                with_payload=True,
                with_vectors=[SPARSE],
            )
            if points:
                self._client.upsert(target, points=self._reembedded(points, embedder), wait=True)
                copied += len(points)
                logger.info("Copied %d chunks", copied)
            if offset is None:
                return copied

    @staticmethod
    def _reembedded(points: Sequence[models.Record], embedder: Embedder) -> list:
        dense = embedder.embed_documents(
            [embedding_text(p.payload["heading_path"], p.payload["text"]) for p in points]
        )
        return [
            models.PointStruct(
                id=point.id,
                vector={DENSE: vector, SPARSE: point.vector[SPARSE]},
                payload=point.payload,
            )
            for point, vector in zip(points, dense, strict=True)
        ]

    def _ids(self, collection: str) -> set[str]:
        ids, offset = set(), None
        while True:
            points, offset = self._client.scroll(
                collection, limit=1024, offset=offset, with_payload=False, with_vectors=False
            )
            ids.update(str(p.id) for p in points)
            if offset is None:
                return ids


def status(client: QdrantClient, versions: IndexVersions) -> str:
    aliases: dict[str, list[str]] = {}
    for item in client.get_aliases().aliases:
        aliases.setdefault(item.collection_name, []).append(item.alias_name)
    lines = []
    for collection in versions.collections():
        version = versions.version(collection)
        size = client.count(collection, exact=True).count
        names = ", ".join(sorted(aliases.get(collection, []))) or "unused"
        lines.append(f"{collection}  {size} chunks  {version.embedding_model}  [{names}]")
    return "\n".join(lines) or "No index versions yet; the worker creates the first."


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas-reindex", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="list index versions and their aliases")
    build = commands.add_parser("build", help="build the next version with another model")
    build.add_argument("--model", required=True, help="a model directory or Hugging Face name")
    build.add_argument("--force", action="store_true", help="skip the model card check")
    promote = commands.add_parser("promote", help="switch searches to the next version")
    promote.add_argument("--force", action="store_true", help="even if its size differs")
    commands.add_parser("rollback", help="switch searches back to the previous version")
    commands.add_parser("abandon", help="drop the next version")
    commands.add_parser("retire", help="drop the previous version (no rollback after)")
    drop = commands.add_parser("drop", help="delete a version no alias points at")
    drop.add_argument("collection")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    settings = settings or get_settings()
    client = QdrantClient(url=settings.qdrant_url)
    versions = IndexVersions(client, settings.qdrant_collection, settings.embedding_model)
    reindex = Reindex(
        client,
        versions,
        lambda model: SentenceTransformerEmbedder(model, settings.embedding_batch_size),
    )
    try:
        if args.command == "status":
            print(status(client, versions))
        elif args.command == "build":
            if not args.force:
                check_model_card(args.model)
            print(f"Built the next version: {reindex.build(args.model)} chunks")
        elif args.command == "promote":
            reindex.promote(args.force)
        elif args.command == "rollback":
            versions.rollback()
        elif args.command == "abandon":
            versions.abandon()
        elif args.command == "retire":
            versions.retire()
        else:
            versions.drop(args.collection)
    except (ReindexError, IndexVersionError) as error:
        print(error, file=sys.stderr)
        return 1
    if args.command != "status":
        print(status(client, versions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
