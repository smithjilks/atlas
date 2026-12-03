"""The corpus as the search index holds it: the worker's own chunks, and which documents are
held out of training.

Training and evaluation both use the chunks the worker makes (the evaluation harness indexes the
corpus with the worker's code), embedded exactly as the worker embeds them: heading path, then
text.
"""

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from atlas_ingest.chunking import embedding_text

# Documents kept out of training, so evaluation measures documents the model never saw.
HELD_OUT_SHARE = 0.3


@dataclass(frozen=True)
class Passage:
    id: str
    filename: str
    # The chunk as stored, for matching quotes.
    text: str
    # The chunk as embedded.
    embedded: str


def load() -> list[Passage]:
    """Every chunk of the evaluation corpus, in document and reading order."""
    from atlas_eval import indexing

    client = indexing.build()
    points, offset = [], None
    while True:
        page, offset = client.scroll(
            indexing.COLLECTION, limit=256, offset=offset, with_payload=True
        )
        points.extend(page)
        if offset is None:
            break
    passages = [
        Passage(
            str(point.id),
            point.payload["filename"],
            point.payload["text"],
            embedding_text(point.payload["heading_path"], point.payload["text"]),
        )
        for point in points
    ]
    order = {
        p.id: (p.filename, point.payload["chunk_index"])
        for p, point in zip(passages, points, strict=True)
    }
    return sorted(passages, key=lambda p: order[p.id])


def held_out(filenames: Iterable[str], share: float = HELD_OUT_SHARE) -> frozenset[str]:
    """A fixed share of the documents, chosen by a hash of their names so the split doesn't
    depend on order and stays put when documents are added."""
    names = sorted(set(filenames), key=lambda n: hashlib.sha256(n.encode()).hexdigest())
    return frozenset(names[: round(len(names) * share)])


def split(passages: Sequence[Passage]) -> tuple[list[Passage], list[Passage]]:
    """(training, held out)."""
    out = held_out(p.filename for p in passages)
    return [p for p in passages if p.filename not in out], [
        p for p in passages if p.filename in out
    ]
