"""atlas-train: fine-tune the embedding model on questions about the company's documents.

atlas-train pairs [--budget 0.10]   # write queries for each passage (needs ANTHROPIC_API_KEY)
"""

import argparse
import logging
import sys

from atlas_train import pairs, passages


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
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    return _pairs(args)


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


if __name__ == "__main__":
    sys.exit(main())
