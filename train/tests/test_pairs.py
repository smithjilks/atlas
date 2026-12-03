from types import SimpleNamespace

import pytest

from atlas_train import pairs, passages
from atlas_train.pairs import Pairs
from atlas_train.passages import Passage

PASSAGES = [
    Passage(
        "a1", "leave.pdf", "Full-time employees get 25 days of annual leave.", "Leave\n\n25 days"
    ),
    Passage("a2", "leave.pdf", "Carry over up to five days into the next year.", "Leave\n\ncarry"),
    Passage(
        "b1", "travel.pdf", "The hotel limit in Paris is 220 euros a night.", "Travel\n\nhotel"
    ),
]


def test_held_out_documents_do_not_depend_on_order_and_survive_additions():
    names = [f"doc-{i}.pdf" for i in range(20)]
    held = passages.held_out(names)
    assert len(held) == 6
    assert passages.held_out(reversed(names)) == held
    # A new document can join the held-out share, but nothing moves from held out to trained on
    # unless the share itself grows past it.
    assert len(held & passages.held_out([*names, "new.pdf"])) >= 5


def test_split_keeps_documents_whole():
    training, held = passages.split(PASSAGES)
    assert {p.filename for p in training}.isdisjoint({p.filename for p in held})
    assert len(training) + len(held) == len(PASSAGES)


def test_pairs_round_trip_and_drop_duplicates(tmp_path):
    assert pairs._clean(["How  long?", "how long?", "", "Hotel limit"]) == (
        "How long?",
        "Hotel limit",
    )
    rows = [Pairs("a1", "leave.pdf", "text", ("q1",), "claude-haiku-5-5")]
    pairs.save(rows, tmp_path / "pairs.jsonl")
    assert pairs.load(tmp_path / "pairs.jsonl") == rows


def test_estimate_prices_every_request_before_any_call():
    counted = []

    def count_tokens(**request):
        counted.append(request)
        return SimpleNamespace(input_tokens=1000)

    client = SimpleNamespace(messages=SimpleNamespace(count_tokens=count_tokens))
    tokens_in, tokens_out, dollars = pairs.estimate(client, "claude-haiku-5-5", PASSAGES, n=5)
    assert len(counted) == 3
    assert counted[0]["output_format"] is pairs._Queries
    assert tokens_in == 3000
    assert tokens_out == 3 * 5 * pairs.OUTPUT_TOKENS_PER_QUESTION
    assert dollars == pytest.approx((3000 * 0.10 + tokens_out * 0.50) / 1e6)
