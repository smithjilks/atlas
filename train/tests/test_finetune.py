import numpy as np

from atlas_eval.golden import Pair
from atlas_train import card, evaluate, finetune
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


class KeywordModel:
    """Embeds by which of a few words a text contains, so rankings are predictable."""

    WORDS = ("leave", "carry", "hotel")

    def encode(self, texts, **_):
        vectors = np.array(
            [[1.0 if w in t.lower() else 0.0 for w in self.WORDS] + [0.01] for t in texts]
        )
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_a_golden_question_is_relevant_to_the_passages_holding_its_quote():
    question = Pair(
        id="q",
        question="How many days of leave?",
        reference="25",
        kind="fact",
        source="leave.pdf",
        quote="get 25 days of annual leave",
    )
    unanswerable = Pair(
        id="u", question="Pets?", reference="Unknown", kind="unanswerable", source=None, quote=None
    )
    queries = evaluate.golden_queries(
        [question, unanswerable], PASSAGES, frozenset({"leave.pdf", "travel.pdf"})
    )
    assert queries == [evaluate.Query("How many days of leave?", frozenset({"a1"}))]
    assert evaluate.golden_queries([question], PASSAGES, frozenset({"travel.pdf"})) == []


def test_measure_scores_rank_of_the_first_relevant_passage():
    queries = [
        evaluate.Query("hotel", frozenset({"b1"})),  # rank 1
        evaluate.Query("carry", frozenset({"a2"})),  # rank 1
        evaluate.Query("leave carry", frozenset({"b1"})),  # rank 3
    ]
    scores = evaluate.measure(KeywordModel(), "plain", PASSAGES, queries)
    assert scores == {
        "questions": 3,
        "recall@1": 66.7,
        "recall@5": 100.0,
        "recall@10": 100.0,
        "mrr": round(100 * (1 + 1 + 1 / 3) / 3, 1),
    }


def test_bge_models_and_models_tuned_from_them_get_the_query_instruction():
    assert evaluate.query_text("BAAI/bge-small-en-v1.5", "q").endswith("passages: q")
    assert evaluate.query_text("/models/atlas-bge-small-ft-1234", "q").endswith("passages: q")
    assert evaluate.query_text("other", "q") == "q"


def test_generated_queries_point_at_their_own_passage():
    rows = [Pairs("a1", "leave.pdf", "p", ("q1", "q2")), Pairs("b1", "travel.pdf", "p", ("q3",))]
    assert evaluate.generated_queries(rows, frozenset({"travel.pdf"})) == [
        evaluate.Query("q3", frozenset({"b1"}))
    ]


def test_the_model_name_changes_with_its_inputs():
    rows = [Pairs("a1", "leave.pdf", "text", ("q1",))]
    params = finetune.Hyperparameters()
    name = finetune.version(rows, "base", params)
    assert name == finetune.version(rows, "base", params)
    assert name != finetune.version(rows, "base", finetune.Hyperparameters(epochs=3))
    assert name != finetune.version([Pairs("a1", "leave.pdf", "text", ("q2",))], "base", params)


def _results(base: float, tuned: float, mrr_tuned: float) -> dict:
    scores = {"questions": 10, "recall@1": 80.0, "recall@10": 100.0}
    return {
        card.GATE_SET: {
            "base": {**scores, "recall@5": base, "mrr": 90.0},
            "tuned": {**scores, "recall@5": tuned, "mrr": mrr_tuned},
        }
    }


def test_the_gate_fails_on_any_drop_on_held_out_golden_questions(tmp_path):
    assert card.passed(_results(95.0, 95.0, 91.0))
    assert not card.passed(_results(95.0, 94.0, 99.0))
    assert not card.passed(_results(95.0, 99.0, 89.9))
    model_card = {
        "name": "m",
        "base_model": "base",
        "hyperparameters": {},
        "data": {
            "pairs": 1,
            "passages": 1,
            "generator": "g",
            "training_documents": ["a"],
            "held_out_documents": ["b"],
        },
        "results": _results(95.0, 96.0, 91.0),
        "passed": True,
    }
    card.write(tmp_path, model_card)
    assert card.read(tmp_path) == model_card
    assert "95.0 → 96.0" in (tmp_path / "README.md").read_text()
