from atlas_eval import golden, review


def test_decisions_are_saved_and_accepted_pairs_become_golden(tmp_path) -> None:
    candidates, gold = tmp_path / "candidates.jsonl", tmp_path / "golden.jsonl"
    golden.save(
        candidates,
        [
            golden.Pair("p-1", "Q1?", "A1", "unanswerable"),
            golden.Pair("p-2", "Q2?", "A2", "unanswerable"),
            golden.Pair("p-3", "Q3?", "A3", "unanswerable"),
            golden.Pair("p-4", "Q4?", "A4", "unanswerable"),
        ],
    )
    answers = iter(["a", "r", "wrong answer", "e", "", "A3, edited", "s"])
    review.run(candidates, gold, ask=lambda _: next(answers), say=lambda _: None)

    saved = {p.id: p for p in golden.load(candidates)}
    assert saved["p-1"].status == "accepted"
    assert (saved["p-2"].status, saved["p-2"].note) == ("rejected", "wrong answer")
    assert (saved["p-3"].status, saved["p-3"].reference) == ("accepted", "A3, edited")
    assert saved["p-4"].status == "candidate"
    assert [p.id for p in golden.load(gold)] == ["p-1", "p-3"]


def test_quitting_keeps_earlier_decisions(tmp_path) -> None:
    candidates, gold = tmp_path / "candidates.jsonl", tmp_path / "golden.jsonl"
    golden.save(candidates, [golden.Pair(f"p-{i}", f"Q{i}?", "A", "unanswerable") for i in (1, 2)])
    answers = iter(["a", "q"])
    review.run(candidates, gold, ask=lambda _: next(answers), say=lambda _: None)
    assert [p.status for p in golden.load(candidates)] == ["accepted", "candidate"]
