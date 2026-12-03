"""Training pairs: questions a model writes for each chunk, paired with that chunk.

Contrastive training needs (query, passage) pairs, and the company's own documents have none:
nobody has logged which passage answered which question. A small model writes them instead, a
handful per chunk, phrased the way employees ask, so the embedding model learns the company's
vocabulary and the gap between how people ask and how policies are written.

Before any call, the input tokens of every request are counted (free) and the run stops if its
estimated cost is over the budget.
"""

import json
import logging
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from atlas_ai.pricing import KNOWN_PRICES
from atlas_train.passages import Passage

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PAIRS = DATA_DIR / "pairs.jsonl"
DEFAULT_MODEL = "claude-haiku-5-5"
PER_PASSAGE = 5
# Generous: questions run 10 to 20 tokens, plus the JSON around them.
OUTPUT_TOKENS_PER_QUESTION = 30

PROMPT = """\
You write search queries for training a company's document search. Given one passage from the \
company's documents, write {n} different queries that this passage answers, as employees would \
type them into the search box:
- mostly questions in everyday words ("Can I...", "How long do I have to..."), not the \
passage's own wording;
- one or two short keyword searches ("hotel limit paris");
- each answerable from this passage alone, about different facts where the passage has several.
Don't mention "the passage" or "the document"."""


class _Queries(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=10)


@dataclass(frozen=True)
class Pairs:
    """The queries written for one passage."""

    passage_id: str
    filename: str
    passage: str
    queries: tuple[str, ...]
    # The model that wrote the queries.
    generator: str = DEFAULT_MODEL


def _request(passage: Passage, n: int) -> dict:
    return {
        "system": PROMPT.format(n=n),
        "messages": [{"role": "user", "content": f"<passage>\n{passage.embedded}\n</passage>"}],
    }


def estimate(
    client, model: str, passages: Sequence[Passage], n: int = PER_PASSAGE
) -> tuple[int, int, float]:
    """(input tokens, output tokens, dollars) for generating queries for these passages."""
    input_tokens = sum(
        client.messages.count_tokens(
            model=model, output_format=_Queries, **_request(p, n)
        ).input_tokens
        for p in passages
    )
    output_tokens = len(passages) * n * OUTPUT_TOKENS_PER_QUESTION
    price_in, price_out = KNOWN_PRICES[model]
    return input_tokens, output_tokens, (input_tokens * price_in + output_tokens * price_out) / 1e6


def generate(
    client, model: str, passages: Sequence[Passage], n: int = PER_PASSAGE
) -> tuple[list[Pairs], int, int]:
    """Queries for each passage, and the input and output tokens actually used."""
    generated, used_in, used_out = [], 0, 0
    for i, passage in enumerate(passages, start=1):
        response = client.messages.parse(
            model=model, max_tokens=1024, output_format=_Queries, **_request(passage, n)
        )
        used_in += response.usage.input_tokens
        used_out += response.usage.output_tokens
        queries = _clean((response.parsed_output or _Queries(queries=["-"])).queries)
        if queries:
            generated.append(Pairs(passage.id, passage.filename, passage.embedded, queries, model))
        if i % 20 == 0:
            logger.info("%d of %d passages", i, len(passages))
    return generated, used_in, used_out


def _clean(queries: Iterable[str]) -> tuple[str, ...]:
    seen, kept = set(), []
    for query in queries:
        query = " ".join(query.split())
        if len(query) < 3 or query.lower() in seen:
            continue
        seen.add(query.lower())
        kept.append(query)
    return tuple(kept)


def save(pairs: Iterable[Pairs], path: Path = PAIRS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as out:
        for row in pairs:
            out.write(json.dumps({**asdict(row), "queries": list(row.queries)}) + "\n")


def load(path: Path = PAIRS) -> list[Pairs]:
    with path.open() as rows:
        return [
            Pairs(r["passage_id"], r["filename"], r["passage"], tuple(r["queries"]), r["generator"])
            for r in map(json.loads, rows)
        ]
