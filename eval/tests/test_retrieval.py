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
