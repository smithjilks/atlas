"""Turning a run into scores, a Markdown report, and a comparison with a baseline.

Every score is on a 0-100 scale, so "3 points" means the same thing for each of them.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    description: str


METRICS: tuple[Metric, ...] = (
    Metric("faithfulness", "Faithfulness", "claims in the answer supported by the passages"),
    Metric(
        "answer_relevancy", "Answer relevance", "how directly the answer addresses the question"
    ),
    Metric("context_precision", "Context precision", "useful passages ranked above useless ones"),
    Metric("context_recall", "Context recall", "reference facts found in the passages"),
    Metric("correct", "Correct (judge)", "answers the judge scored 4 or 5 of 5"),
    Metric(
        "abstention", "Says it doesn't know", "unanswerable questions answered with 'I don't know'"
    ),
    Metric("hit_rate", "Retrieval hit rate", "expected document among the passages"),
    Metric("mrr", "Retrieval MRR", "how high the expected document ranks"),
)
GATED = "faithfulness"


def scores(report: dict) -> dict[str, float | None]:
    results = report["results"]
    answerable = [r for r in results if r["kind"] != "unanswerable"]
    unanswerable = [r for r in results if r["kind"] == "unanswerable"]

    def avg(rows: Sequence[dict], key: str) -> float | None:
        values = [r["scores"][key] for r in rows if r["scores"].get(key) is not None]
        return round(100 * mean(values), 1) if values else None

    def share(rows: Sequence[dict], test) -> float | None:
        judged = [r for r in rows if r["scores"].get("correctness") is not None]
        return round(100 * sum(map(test, judged)) / len(judged), 1) if judged else None

    return {
        "faithfulness": avg(answerable, "faithfulness"),
        "answer_relevancy": avg(answerable, "answer_relevancy"),
        "context_precision": avg(answerable, "context_precision"),
        "context_recall": avg(answerable, "context_recall"),
        "correct": share(answerable, lambda r: r["scores"]["correctness"] >= 4),
        "abstention": share(unanswerable, lambda r: r["scores"]["correctness"] >= 4),
        "hit_rate": avg(answerable, "hit"),
        "mrr": avg(answerable, "reciprocal_rank"),
    }


def summarise(report: dict) -> dict:
    report["scores"] = scores(report)
    report["errors"] = sum(r["error"] is not None for r in report["results"])
    return report


def markdown(report: dict) -> str:
    s = report["scores"]
    config, usage = report["config"], report["usage"]
    lines = [
        f"## Evaluation: {report['questions']} questions",
        "",
        f"Answers by `{config['answer_model']}`, judged by `{config['judge_model']}`, "
        f"in {report['seconds']} s"
        + (f", about ${usage['costUsd']:.2f}." if usage.get("costUsd") is not None else "."),
        "",
        "| Metric | Score | What it measures |",
        "|---|---:|---|",
    ]
    lines += [f"| {m.label} | {_fmt(s.get(m.key))} | {m.description} |" for m in METRICS]
    lines += ["", *_worst(report)]
    if report.get("errors"):
        lines += ["", f"{report['errors']} questions failed to answer; see the JSON report."]
    return "\n".join(lines) + "\n"


def _worst(report: dict, n: int = 5) -> list[str]:
    wrong = sorted(
        (r for r in report["results"] if (r["scores"].get("correctness") or 5) <= 2),
        key=lambda r: r["scores"]["correctness"],
    )[:n]
    if not wrong:
        return []
    lines = ["<details><summary>Lowest-scored answers</summary>", ""]
    for r in wrong:
        lines += [
            f"- **{r['id']}** ({r['kind']}): {r['question']}",
            f"  - expected: {r['reference']}",
            f"  - got: {' '.join(r['answer'].split())[:300]}",
            f"  - judge: {r['judge_reasoning']}",
        ]
    return [*lines, "", "</details>"]


@dataclass(frozen=True)
class Comparison:
    table: str
    failed: bool
    comparable: bool = True


def compare(base: dict, head: dict, max_drop: float = 3.0) -> Comparison:
    """A table of head against base; failed when faithfulness fell by more than max_drop. Runs that
    asked different questions or used different models can't be compared, so nothing is gated."""
    if (reason := _incomparable(base, head)) is not None:
        return Comparison(
            f"**Not gated: main's baseline can't be compared with this run ({reason}).** "
            "If this PR changes the questions or models on purpose, refresh `eval/baseline.json` "
            "with `make eval-baseline` in the same PR.",
            failed=False,
            comparable=False,
        )
    b, h = base["scores"], head["scores"]
    lines = ["| Metric | main | this PR | Change |", "|---|---:|---:|---:|"]
    failed = False
    for m in METRICS:
        before, after = b.get(m.key), h.get(m.key)
        change = None if before is None or after is None else round(after - before, 1)
        flag = ""
        if m.key == GATED and change is not None and change < -max_drop:
            failed, flag = True, " ❌"
        elif change is not None and change < -max_drop:
            flag = " ⚠️"
        lines.append(
            f"| {m.label}{' (gate)' if m.key == GATED else ''} | {_fmt(before)} | {_fmt(after)} "
            f"| {_signed(change)}{flag} |"
        )
    verdict = (
        f"**Faithfulness fell by more than {max_drop:g} points: this PR fails the eval gate.**"
        if failed
        else f"Faithfulness is within {max_drop:g} points of main."
    )
    return Comparison("\n".join([*lines, "", verdict]), failed)


def _incomparable(base: dict, head: dict) -> str | None:
    # Retrieval settings may differ: they're what a retrieval change is measured by.
    for key in ("answer_model", "judge_model"):
        if base["config"].get(key) != head["config"].get(key):
            return f"{key} is {base['config'].get(key)} on main, {head['config'].get(key)} here"
    if sorted(r["id"] for r in base["results"]) != sorted(r["id"] for r in head["results"]):
        return "they scored different questions"
    return None


def write(report: dict, name: str, directory: Path = REPORTS_DIR) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    json_path, md_path = directory / f"{name}.json", directory / f"{name}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    md_path.write_text(markdown(report))
    return json_path, md_path


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"


def _signed(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.1f}"
