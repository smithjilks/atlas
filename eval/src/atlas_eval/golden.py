"""The golden set: questions with a reference answer and the passage that supports it.

Candidates live in golden/candidates.jsonl. Only pairs a person has accepted with the review
script count: they are written to golden/golden.jsonl, which is what the runner reads.

A pair's ``quote`` must appear in its source document (compared ignoring case, punctuation and
spacing), so every reference answer is anchored to text that really is in the corpus. Questions
the corpus can't answer have no source and expect the assistant to say it doesn't know.
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from atlas_eval import corpus

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "golden"
CANDIDATES = GOLDEN_DIR / "candidates.jsonl"
GOLDEN = GOLDEN_DIR / "golden.jsonl"

Kind = Literal["fact", "table", "reasoning", "near-miss", "unanswerable"]
Status = Literal["candidate", "accepted", "rejected"]
KINDS: tuple[Kind, ...] = ("fact", "table", "reasoning", "near-miss", "unanswerable")


@dataclass(frozen=True)
class Pair:
    id: str
    question: str
    reference: str
    kind: Kind
    source: str | None = None  # the corpus file name, e.g. annual-leave-policy.pdf
    quote: str | None = None
    origin: str = "drafted"  # drafted by hand, or "generated:<model>"
    status: Status = "candidate"
    note: str | None = None  # the reviewer's note

    @property
    def answerable(self) -> bool:
        return self.kind != "unanswerable"


def load(path: Path) -> list[Pair]:
    if not path.exists():
        return []
    return [Pair(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def save(path: Path, pairs: Iterable[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(asdict(p), ensure_ascii=False) for p in pairs]
    path.write_text("".join(f"{line}\n" for line in lines))


def normalise(text: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text.lower()).split())


def problems(pairs: Sequence[Pair], sources: Sequence[corpus.Source] | None = None) -> list[str]:
    """What's wrong with a set of pairs: unknown sources, quotes not in the source, duplicates."""
    texts = {
        s.filename: normalise(corpus.plain_text(s))
        for s in (sources if sources is not None else corpus.load())
    }
    found: list[str] = []
    seen_ids: set[str] = set()
    seen_questions: dict[str, str] = {}
    for pair in pairs:
        where = f"{pair.id}:"
        if pair.id in seen_ids:
            found.append(f"{where} duplicate id")
        seen_ids.add(pair.id)
        if (earlier := seen_questions.get(normalise(pair.question))) is not None:
            found.append(f"{where} same question as {earlier}")
        seen_questions[normalise(pair.question)] = pair.id
        if pair.kind not in KINDS:
            found.append(f"{where} unknown kind {pair.kind!r}")
        if not pair.question.strip() or not pair.reference.strip():
            found.append(f"{where} empty question or reference")
        if not pair.answerable:
            if pair.source or pair.quote:
                found.append(f"{where} an unanswerable question has no source or quote")
            continue
        if pair.source not in texts:
            found.append(f"{where} unknown source {pair.source!r}")
        elif not pair.quote or normalise(pair.quote) not in texts[pair.source]:
            found.append(f"{where} quote not found in {pair.source}")
    return found


def accepted(pairs: Iterable[Pair]) -> list[Pair]:
    return [p for p in pairs if p.status == "accepted"]


def sample(pairs: Iterable[Pair], size: int) -> list[Pair]:
    """size pairs spread evenly over the kinds, the same ones every time: a cheap run that still
    covers tables, reasoning, near-misses and questions the documents can't answer."""
    by_kind: dict[str, list[Pair]] = {}
    for pair in pairs:
        by_kind.setdefault(pair.kind, []).append(pair)
    queues = [iter(group) for group in by_kind.values()]
    chosen: list[Pair] = []
    while queues and len(chosen) < size:
        for queue in list(queues):
            if len(chosen) == size:
                break
            pair = next(queue, None)
            if pair is None:
                queues.remove(queue)
            else:
                chosen.append(pair)
    return chosen


def reviewed(pair: Pair, status: Status, note: str | None = None, **changes: str) -> Pair:
    return replace(pair, status=status, note=note or pair.note, **changes)
