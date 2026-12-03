"""The model card: what a fine-tuned model was trained on, how it scores against the base model,
and whether it passed the gate that lets an index use it.

It is saved next to the model as ``model_card.json`` (read by the worker's reindex job, which
refuses a model that didn't pass) and ``README.md`` (for people).
"""

import json
from pathlib import Path

CARD = "model_card.json"
# The set that decides: real questions about documents the model never saw.
GATE_SET = "golden, held-out documents"
GATE_METRICS = ("recall@5", "mrr")

SET_NOTES = {
    "golden, held-out documents": "reviewed questions about documents left out of training",
    "golden, training documents": "reviewed questions about documents trained on (the golden "
    "questions themselves never are)",
    "generated, held-out documents": "generated questions about documents left out of training",
}


def passed(results: dict[str, dict[str, dict]]) -> bool:
    """The tuned model passes when neither gate metric is worse than the base model's on the
    gate set."""
    base, tuned = results[GATE_SET]["base"], results[GATE_SET]["tuned"]
    return all(tuned[m] >= base[m] for m in GATE_METRICS)


def write(directory: Path, card: dict) -> None:
    (directory / CARD).write_text(json.dumps(card, indent=2) + "\n")
    (directory / "README.md").write_text(markdown(card))


def read(directory: Path) -> dict:
    return json.loads((directory / CARD).read_text())


def markdown(card: dict) -> str:
    lines = [
        f"# {card['name']}",
        "",
        f"`{card['base_model']}` fine-tuned on questions about the Atlas sample corpus "
        "(Larkspur Logistics), with MultipleNegativesRankingLoss and mined hard negatives.",
        "",
        f"**Gate: {'passed' if card['passed'] else 'failed'}** (no drop in "
        f"{' or '.join(GATE_METRICS)} on {GATE_SET}).",
        "",
        "## Dense retrieval, base vs fine-tuned",
        "",
        "| Questions | n | recall@1 | recall@5 | recall@10 | MRR |",
        "|---|---:|---|---|---|---|",
    ]
    for name, scores in card["results"].items():
        base, tuned = scores["base"], scores["tuned"]
        cells = [f"{base[m]} → {tuned[m]}" for m in ("recall@1", "recall@5", "recall@10", "mrr")]
        lines.append(f"| {name} | {base['questions']} | " + " | ".join(cells) + " |")
    lines += ["", *[f"- *{name}*: {note}." for name, note in SET_NOTES.items()], ""]
    data = card["data"]
    lines += [
        "## Training data",
        "",
        f"- {data['pairs']} generated query-passage pairs over {data['passages']} passages from "
        f"{len(data['training_documents'])} documents; queries written by `{data['generator']}`.",
        f"- Held out: {', '.join(data['held_out_documents'])}.",
        f"- Hyperparameters: `{json.dumps(card['hyperparameters'])}`.",
        "",
    ]
    return "\n".join(lines)
