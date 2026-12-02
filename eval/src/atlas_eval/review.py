"""Reviewing candidates by hand: each one is shown with the passage it claims to come from, and
the reviewer accepts, edits, rejects or skips it. Decisions are saved after every answer, so a
review can stop and resume. Accepted pairs are copied to golden/golden.jsonl.

    uv run atlas-eval review            # candidates not yet decided
    uv run atlas-eval review --all      # everything, to change earlier decisions
"""

import textwrap
from collections.abc import Callable
from pathlib import Path

from atlas_eval import corpus, golden

_HELP = "[a]ccept  [e]dit  [r]eject  [s]kip  [q]uit"


def context(pair: golden.Pair, sources: dict[str, corpus.Source]) -> str:
    """The quote with the text around it, so the reviewer can check the answer in place."""
    if not pair.source or pair.source not in sources:
        return "(no source: the assistant should say the documents don't answer this)"
    text = corpus.plain_text(sources[pair.source])
    quote = pair.quote or ""
    at = text.lower().find(quote.lower()[:40])
    if at < 0:
        return text[:600]
    start, end = max(0, at - 300), min(len(text), at + len(quote) + 300)
    return f"…{text[start:at]}>>> {text[at : at + len(quote)]} <<<{text[at + len(quote) : end]}…"


def run(
    candidates_path: Path = golden.CANDIDATES,
    golden_path: Path = golden.GOLDEN,
    everything: bool = False,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> None:
    pairs = golden.load(candidates_path)
    sources = {s.filename: s for s in corpus.load()}
    todo = [i for i, p in enumerate(pairs) if everything or p.status == "candidate"]
    say(f"{len(todo)} to review; {len(golden.accepted(pairs))} accepted so far. {_HELP}")
    for n, i in enumerate(todo, 1):
        pair = pairs[i]
        say("")
        say(
            f"[{n}/{len(todo)}] {pair.id} ({pair.kind}, {pair.source or 'no source'})"
            f"{'  — currently ' + pair.status if pair.status != 'candidate' else ''}"
        )
        say(f"Q: {pair.question}")
        say(f"A: {pair.reference}")
        say(
            textwrap.fill(
                context(pair, sources), width=100, initial_indent="   ", subsequent_indent="   "
            )
        )
        while True:
            choice = ask(f"{_HELP} > ").strip().lower()[:1]
            if choice == "a":
                pairs[i] = golden.reviewed(pair, "accepted")
            elif choice == "r":
                pairs[i] = golden.reviewed(pair, "rejected", ask("Why? ").strip() or None)
            elif choice == "e":
                question = ask(f"Question [{pair.question}]: ").strip() or pair.question
                reference = ask(f"Answer [{pair.reference}]: ").strip() or pair.reference
                pairs[i] = golden.reviewed(
                    pair, "accepted", "edited in review", question=question, reference=reference
                )
            elif choice == "s":
                break
            elif choice == "q":
                _save(pairs, candidates_path, golden_path, say)
                return
            else:
                continue
            _save(pairs, candidates_path, golden_path, say)
            break
    _save(pairs, candidates_path, golden_path, say)


def _save(pairs, candidates_path: Path, golden_path: Path, say) -> None:
    golden.save(candidates_path, pairs)
    accepted = golden.accepted(pairs)
    golden.save(golden_path, accepted)
    say(
        f"Saved: {len(accepted)} accepted, "
        f"{sum(p.status == 'rejected' for p in pairs)} rejected, "
        f"{sum(p.status == 'candidate' for p in pairs)} still to review."
    )
