"""atlas-train: fine-tune the embedding model on questions about the company's documents.

atlas-train pairs [--budget 0.10]   # write queries for each passage (needs ANTHROPIC_API_KEY)
atlas-train finetune                # train, compare with the base model, write the model card
atlas-train evaluate --model PATH   # compare any model with the base model, no training
"""

import argparse
import dataclasses
import json
import logging
import sys
from pathlib import Path

from atlas_train import card, evaluate, finetune, pairs, passages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas-train", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("pairs", help="generate training queries with a model")
    gen.add_argument("--model", default=pairs.DEFAULT_MODEL)
    gen.add_argument("--per-passage", type=int, default=pairs.PER_PASSAGE)
    gen.add_argument(
        "--budget", type=float, default=0.10, help="stop before calling if the estimate is over"
    )
    gen.add_argument("--dry-run", action="store_true", help="estimate the cost only")
    tune = commands.add_parser("finetune", help="fine-tune, evaluate and write the model card")
    tune.add_argument("--output", type=Path, help="default: models/atlas-bge-small-ft-<digest>")
    tune.add_argument("--epochs", type=int, default=finetune.Hyperparameters.epochs)
    ev = commands.add_parser("evaluate", help="compare a model with the base model")
    ev.add_argument("--model", required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if args.command == "pairs":
        return _pairs(args)
    if args.command == "finetune":
        return _finetune(args)
    return _evaluate(args)


def _pairs(args) -> int:
    import anthropic

    client = anthropic.Anthropic()
    corpus = passages.load()
    tokens_in, tokens_out, dollars = pairs.estimate(client, args.model, corpus, args.per_passage)
    print(
        f"{len(corpus)} passages: about {tokens_in} input and {tokens_out} output tokens, "
        f"${dollars:.4f} with {args.model}"
    )
    if args.dry_run:
        return 0
    if dollars > args.budget:
        print(f"Over the ${args.budget:.2f} budget; nothing was generated.", file=sys.stderr)
        return 1
    rows, used_in, used_out = pairs.generate(client, args.model, corpus, args.per_passage)
    pairs.save(rows)
    price_in, price_out = pairs.KNOWN_PRICES[args.model]
    print(
        f"Wrote {sum(len(r.queries) for r in rows)} queries for {len(rows)} passages to "
        f"{pairs.PAIRS}; used {used_in} input and {used_out} output tokens "
        f"(${(used_in * price_in + used_out * price_out) / 1e6:.4f})"
    )
    return 0


def _finetune(args) -> int:
    rows = pairs.load()
    corpus = passages.load()
    _check_current(rows, corpus)
    held_out = passages.held_out(p.filename for p in corpus)
    training = [r for r in rows if r.filename not in held_out]
    params = finetune.Hyperparameters(epochs=args.epochs)
    name = f"atlas-bge-small-ft-{finetune.version(training, finetune.BASE_MODEL, params)}"
    output = args.output or finetune.MODELS_DIR / name
    tuned = finetune.train(training, output, params=params)
    results = _compare(tuned, str(output), corpus, rows, held_out)
    model_card = {
        "name": output.name,
        "base_model": finetune.BASE_MODEL,
        "hyperparameters": dataclasses.asdict(params),
        "data": {
            "pairs": sum(len(r.queries) for r in training),
            "passages": len(training),
            "generator": rows[0].generator if rows else None,
            "training_documents": sorted({r.filename for r in training}),
            "held_out_documents": sorted(held_out),
        },
        "results": results,
    }
    model_card["passed"] = card.passed(results)
    card.write(output, model_card)
    print(card.markdown(model_card))
    print(f"Saved to {output}")
    return 0 if model_card["passed"] else 1


def _evaluate(args) -> int:
    from sentence_transformers import SentenceTransformer

    corpus = passages.load()
    rows = pairs.load()
    held_out = passages.held_out(p.filename for p in corpus)
    model = SentenceTransformer(args.model, device="cpu")
    print(json.dumps(_compare(model, args.model, corpus, rows, held_out), indent=2))
    return 0


def _compare(tuned, tuned_name: str, corpus, rows, held_out: frozenset[str]) -> dict:
    from sentence_transformers import SentenceTransformer

    from atlas_eval import golden

    questions = golden.accepted(golden.load(golden.GOLDEN))
    seen = frozenset(p.filename for p in corpus) - held_out
    sets = {
        "golden, held-out documents": evaluate.golden_queries(questions, corpus, held_out),
        "golden, training documents": evaluate.golden_queries(questions, corpus, seen),
        "generated, held-out documents": evaluate.generated_queries(rows, held_out),
    }
    base = SentenceTransformer(finetune.BASE_MODEL, device="cpu")
    return {
        name: {
            "base": evaluate.measure(base, finetune.BASE_MODEL, corpus, queries),
            "tuned": evaluate.measure(tuned, tuned_name, corpus, queries),
        }
        for name, queries in sets.items()
    }


def _check_current(rows, corpus) -> None:
    """The pairs must be for the chunks the corpus has now."""
    current = {p.id: p.embedded for p in corpus}
    stale = [r.passage_id for r in rows if current.get(r.passage_id) != r.passage]
    if stale:
        raise SystemExit(
            f"{len(stale)} pairs are for passages the corpus no longer has (the documents or the "
            "chunking changed): run `atlas-train pairs` again."
        )


if __name__ == "__main__":
    sys.exit(main())
