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


def test_a_sample_spreads_over_the_kinds_and_is_stable() -> None:
    pairs = [
        golden.Pair(f"{kind}-{i}", f"q {kind} {i}", "r", kind, None, None)
        for kind in ("fact", "table", "unanswerable")
        for i in range(5)
    ]
    chosen = golden.sample(pairs, 7)
    assert [p.kind for p in chosen][:3] == ["fact", "table", "unanswerable"]
    assert len(chosen) == 7
    assert golden.sample(pairs, 7) == chosen
    assert len(golden.sample(pairs, 100)) == 15


def test_the_multi_hop_questions_are_anchored_in_two_places() -> None:
    pairs = golden.load(golden.MULTI_HOP)

    assert len(pairs) == 30
    assert golden.problems(pairs) == []
    assert all(p.kind == "multi-hop" and len(p.evidence) >= 2 for p in pairs)
    assert all((p.source, p.quote) == tuple(p.evidence[0].values()) for p in pairs)


def test_multi_hop_evidence_is_checked_too() -> None:
    sources = [
        corpus.Source("a", "A", "html", "Department heads sign statements of work."),
        corpus.Source("b", "B", "html", "Department heads approve up to 50,000 euros."),
    ]
    pairs = [
        golden.Pair(
            "m-1",
            "How much can a statement's signer approve?",
            "50,000 euros",
            "multi-hop",
            "a.html",
            "sign statements of work",
            evidence=(
                {"source": "a.html", "quote": "sign statements of work"},
                {"source": "b.html", "quote": "approve up to 60,000 euros"},
            ),
        ),
        golden.Pair("m-2", "One hop?", "x", "multi-hop", "a.html", "sign statements of work"),
    ]

    assert golden.problems(pairs, sources) == [
        "m-1: evidence 2: quote not found in b.html",
        "m-2: a multi-hop question needs two pieces of evidence",
    ]


def test_saving_keeps_the_main_sets_lines_unchanged(tmp_path) -> None:
    path = tmp_path / "pairs.jsonl"
    pair = golden.Pair("a", "q", "r", "fact", "leave.html", "quote")

    golden.save(path, [pair])

    assert "evidence" not in path.read_text()
    assert golden.load(path) == [pair]
