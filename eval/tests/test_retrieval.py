import uuid

from atlas_ai.retrieval import Passage
from atlas_eval import retrieval
from atlas_eval.golden import Pair


def passage(filename: str, text: str) -> Passage:
    return Passage("d", filename, (), (), None, text, 1.0)


class Fixed:
    def __init__(self, answers: dict[str, list[Passage]]) -> None:
        self.answers = answers

    def retrieve(self, tenant_id, question):
        return self.answers[question]


def test_a_quote_counts_despite_spacing_and_punctuation_from_parsing() -> None:
    assert retrieval.holds_quote("Staff get  25 days' leave,\nplus bank holidays.", "25 days leave")
    assert not retrieval.holds_quote("Staff get 20 days.", "25 days of annual leave")


def test_scores_ranks_quotes_and_empty_results() -> None:
    pairs = [
        Pair("a", "qa", "r", "fact", "leave.pdf", "25 days of leave"),
        Pair("b", "qb", "r", "table", "rates.pdf", "mileage is 45p"),
        Pair("c", "qc", "r", "unanswerable"),
    ]
    retriever = Fixed(
        {
            "qa": [passage("other.pdf", "x"), passage("leave.pdf", "Staff get 25 days of leave.")],
            "qb": [passage("other.pdf", "nothing useful")],
            "qc": [],
        }
    )

    outcomes = retrieval.measure(pairs, retriever, uuid.uuid4())
    summary = retrieval.summarise(outcomes)

    assert [o.quote_rank for o in outcomes] == [2, None, None]
    assert summary["hit_rate"] == 50.0
    assert summary["mrr"] == 25.0
    assert (summary["quote_recall"], summary["quote_at_1"], summary["quote_at_3"]) == (50, 0, 50)
    assert summary["empty_when_unanswerable"] == 100.0
    assert summary["empty_when_answerable"] == 0.0


def test_nearest_rank_percentile() -> None:
    values = sorted(float(v) for v in range(1, 21))
    assert retrieval.percentile(values, 95) == 19.0
    assert retrieval.percentile(values, 50) == 10.0
    assert retrieval.percentile([5.0], 95) == 5.0


def test_multi_hop_questions_count_each_passage_the_answer_needs() -> None:
    evidence = (
        {"source": "guide.html", "quote": "signed by a department head"},
        {"source": "procurement.pdf", "quote": "up to 50,000 euros"},
    )
    pairs = [
        Pair("m1", "q1", "r", "multi-hop", "guide.html", evidence[0]["quote"], evidence=evidence),
        Pair("m2", "q2", "r", "multi-hop", "guide.html", evidence[0]["quote"], evidence=evidence),
    ]
    both = [
        passage("guide.html", "A statement of work signed by a department head."),
        passage("procurement.pdf", "Department head: up to 50,000 euros."),
    ]
    retriever = Fixed({"q1": both, "q2": both[:1]})

    outcomes = retrieval.measure(pairs, retriever, uuid.uuid4())
    summary = retrieval.summarise(outcomes)

    assert [(o.evidence_found, o.evidence_total) for o in outcomes] == [(2, 2), (1, 2)]
    assert summary["evidence_recall"] == 75.0
    assert summary["all_evidence"] == 50.0
    assert retrieval.by_kind(outcomes)["multi-hop"]["all_evidence"] == 50.0


def test_single_hop_runs_report_no_evidence_metrics() -> None:
    pairs = [Pair("a", "qa", "r", "fact", "leave.pdf", "25 days")]
    outcomes = retrieval.measure(pairs, Fixed({"qa": []}), uuid.uuid4())

    assert "evidence_recall" not in retrieval.summarise(outcomes)
