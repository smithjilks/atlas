import pytest

from atlas_eval import report


def result(kind="fact", **scores):
    return {
        "id": "x",
        "kind": kind,
        "question": "q",
        "reference": "r",
        "answer": "a",
        "judge_reasoning": "",
        "error": None,
        "scores": scores,
    }


def run_with(faithfulness: float) -> dict:
    return report.summarise(
        {
            "config": {"answer_model": "a", "judge_model": "j"},
            "questions": 3,
            "seconds": 1,
            "usage": {"costUsd": 0.5},
            "results": [
                result(faithfulness=faithfulness, correctness=5, hit=1.0, reciprocal_rank=0.5),
                result(faithfulness=None, correctness=2, hit=0.0, reciprocal_rank=0.0),
                result("unanswerable", correctness=5),
            ],
        }
    )


def test_scores_are_on_a_hundred_point_scale_and_skip_missing_values() -> None:
    scores = run_with(0.9)["scores"]
    assert scores["faithfulness"] == 90.0
    assert scores["correct"] == 50.0
    assert scores["abstention"] == 100.0
    assert (scores["hit_rate"], scores["mrr"]) == (50.0, 25.0)
    assert scores["context_recall"] is None


@pytest.mark.parametrize(("head", "fails"), [(0.869, True), (0.871, False), (0.95, False)])
def test_the_gate_fails_when_faithfulness_drops_more_than_three_points(head, fails) -> None:
    comparison = report.compare(run_with(0.90), run_with(head))
    assert comparison.failed is fails
    assert "Faithfulness (gate)" in comparison.table


def test_the_markdown_report_lists_scores_and_the_worst_answers() -> None:
    text = report.markdown(run_with(0.9))
    assert "| Faithfulness | 90.0 |" in text
    assert "about $0.50" in text
    assert "Lowest-scored answers" in text


def test_runs_with_different_questions_or_models_cannot_be_compared() -> None:
    base, other_judge = run_with(0.9), run_with(0.9)
    other_judge["config"]["judge_model"] = "claude-sonnet-5-5"
    assert not report.compare(base, other_judge).comparable
    fewer = run_with(0.5)
    fewer["results"] = fewer["results"][:1]
    comparison = report.compare(base, fewer)
    assert (comparison.comparable, comparison.failed) == (False, False)
    assert "different questions" in comparison.table
