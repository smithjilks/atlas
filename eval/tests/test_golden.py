from atlas_eval import corpus, golden


def test_the_committed_candidates_are_anchored_in_the_corpus() -> None:
    candidates = golden.load(golden.CANDIDATES)
    assert len(candidates) >= 150
    assert golden.problems(candidates) == []


def test_the_golden_set_is_exactly_the_accepted_candidates() -> None:
    accepted = golden.accepted(golden.load(golden.CANDIDATES))
    assert golden.load(golden.GOLDEN) == accepted


def test_problems_catches_misquotes_duplicates_and_bad_unanswerables() -> None:
    source = corpus.Source("leave", "Leave", "html", "Everyone gets 25 days of leave.")
    pairs = [
        golden.Pair("a-1", "How much leave?", "25 days", "fact", "leave.html", "gets 25 DAYS of"),
        golden.Pair("a-2", "How much leave ?", "25", "fact", "leave.html", "gets 30 days"),
        golden.Pair("a-1", "Stock options?", "Not covered", "unanswerable", "leave.html"),
        golden.Pair("a-4", "Parking?", "x", "fact", "missing.html", "x"),
    ]
    assert golden.problems(pairs, [source]) == [
        "a-2: same question as a-1",
        "a-2: quote not found in leave.html",
        "a-1: duplicate id",
        "a-1: an unanswerable question has no source or quote",
        "a-4: unknown source 'missing.html'",
    ]
