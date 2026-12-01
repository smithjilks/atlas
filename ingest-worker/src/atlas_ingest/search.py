"""Searching the index from the command line, to check what a tenant's question would find.

uv run atlas-search --tenant <tenant id> "How many days of leave do we get?"
"""

import argparse
import logging
from uuid import UUID

from qdrant_client import QdrantClient

from atlas_ingest.config import get_settings
from atlas_ingest.embeddings import SentenceTransformerEmbedder
from atlas_ingest.index import EVERYONE, QdrantChunkIndex


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Search one tenant's indexed documents.")
    parser.add_argument("query")
    parser.add_argument("--tenant", required=True, type=UUID)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--group", action="append", default=[EVERYONE], dest="groups")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)

    settings = get_settings()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    index = QdrantChunkIndex(
        QdrantClient(url=settings.qdrant_url), settings.qdrant_collection, embedder.dimension
    )
    hits = index.search(args.tenant, embedder.embed_query(args.query), args.limit, args.groups)
    if not hits:
        print("No matches in this tenant.")
    for rank, hit in enumerate(hits, start=1):
        where = " > ".join(hit.heading_path) or "(no heading)"
        pages = f", p. {', '.join(map(str, hit.pages))}" if hit.pages else ""
        print(f"{rank}. {hit.score:.3f}  {hit.filename}{pages}  [{where}]")
        print(f"   {' '.join(hit.text.split())[:200]}")


if __name__ == "__main__":
    main()
