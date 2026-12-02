"""Re-ranking: the stage's rules with a stand-in scorer, and the real cross-encoder's ordering."""

import uuid

import pytest

from atlas_ai.retrieval import CrossEncoderReranker, Passage, RerankingRetriever, SectionExpansion

TENANT = uuid.uuid4()


def passage(text: str, score: float = 0.5, headings: tuple[str, ...] = ()) -> Passage:
    return Passage("d", f"{text[:8]}.pdf", headings, (1,), None, text, score)


class Candidates:
    def __init__(self, *passages: Passage) -> None:
        self.passages = list(passages)

    def retrieve(self, tenant_id, question):
        return self.passages


class ByLength:
    """Scores longer passages higher, so the expected order is easy to see."""

    def scores(self, question, passages):
        return [len(p.text) / 100 for p in passages]


def test_keeps_the_best_scored_candidates_with_their_new_scores() -> None:
    inner = Candidates(passage("aa"), passage("a" * 50), passage("aaaa"), passage("a" * 30))
    retriever = RerankingRetriever(inner, ByLength(), limit=2)

    passages = retriever.retrieve(TENANT, "q")

    assert [len(p.text) for p in passages] == [50, 30]
    assert [p.score for p in passages] == [0.5, 0.3]


def test_drops_candidates_below_the_minimum_relevance() -> None:
    inner = Candidates(passage("a" * 50), passage("aa"))
    retriever = RerankingRetriever(inner, ByLength(), limit=5, min_relevance=0.1)

    assert [len(p.text) for p in retriever.retrieve(TENANT, "q")] == [50]


def test_no_candidates_no_model_call() -> None:
    class Refuses:
        def scores(self, question, passages):
            assert not passages
            return []

    assert RerankingRetriever(Candidates(), Refuses()).retrieve(TENANT, "q") == []


@pytest.fixture(scope="module")
def reranker() -> CrossEncoderReranker:
    return CrossEncoderReranker("cross-encoder/ms-marco-MiniLM-L6-v2")


def test_the_cross_encoder_puts_the_answer_first(reranker: CrossEncoderReranker) -> None:
    question = "How many days of annual leave do staff get?"
    candidates = [
        passage("Annual leave requests go through the HR portal.", headings=("Leave",)),
        passage("Staff get 25 days of paid holiday a year.", headings=("Leave", "Entitlement")),
        passage("The office opens at 8 and closes at 6.", headings=("Hours",)),
    ]

    scores = reranker.scores(question, candidates)

    assert all(0 <= s <= 1 for s in scores)
    assert max(range(3), key=scores.__getitem__) == 1
    assert scores[2] < 0.01


def test_expansion_hands_over_each_section_once_in_rank_order() -> None:
    def chunk(text, section, whole):
        return Passage("d", "f.pdf", (), (1,), section, text, 0.5, whole)

    inner = Candidates(
        chunk("rule part two", "s1", "rule part one. rule part two"),
        chunk("other", "s2", None),
        chunk("rule part one", "s1", "rule part one. rule part two"),
    )

    passages = SectionExpansion(inner).retrieve(TENANT, "q")

    assert [p.text for p in passages] == ["rule part one. rule part two", "other"]
    assert passages[0].matched_text == "rule part two"
    assert passages[1].matched_text is None
