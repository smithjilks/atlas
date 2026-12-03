"""atlas-eval: build and review the golden set, run the evaluation, compare with a baseline.

atlas-eval check                     # validate candidates and the golden set
atlas-eval generate --per-section 2  # draft more candidates (needs ANTHROPIC_API_KEY)
atlas-eval review                    # accept, edit or reject candidates
atlas-eval run [--sample 30]         # answer and score the golden set; writes eval/reports/
atlas-eval retrieval [--set hybrid=false]  # retrieval only, no model calls: free
atlas-eval compare BASE.json HEAD.json [--max-drop 3]
"""

import argparse
import datetime as dt
import logging
import os
import subprocess
import sys
from pathlib import Path

from atlas_eval import corpus, golden, review


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas-eval", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate candidates, the golden set and multi-hop questions")
    commands.add_parser(
        "graph", help="extract entities from chunks with no saved extraction (needs an API key)"
    )
    gen = commands.add_parser("generate", help="draft candidates with a model")
    gen.add_argument("--per-section", type=int, default=2)
    gen.add_argument(
        "--model", default=os.environ.get("ATLAS_EVAL_JUDGE_MODEL", "claude-sonnet-5-5")
    )
    gen.add_argument("--only", nargs="*", help="corpus file names to draft from")
    rev = commands.add_parser("review", help="review candidates by hand")
    rev.add_argument("--all", action="store_true", help="include already reviewed pairs")
    run = commands.add_parser("run", help="answer and score the golden set")
    size = run.add_mutually_exclusive_group()
    size.add_argument("--limit", type=int, help="only the first N questions (a quick check)")
    size.add_argument("--sample", type=int, help="N questions spread evenly over the kinds")
    run.add_argument("--name", help="report file name (default: time and commit)")
    run.add_argument(
        "--answer-model", default=os.environ.get("ATLAS_EVAL_ANSWER_MODEL", "claude-haiku-5-5")
    )
    # Haiku judges by default to keep runs cheap; pass Sonnet for a closer look.
    run.add_argument(
        "--judge-model", default=os.environ.get("ATLAS_EVAL_JUDGE_MODEL", "claude-haiku-5-5")
    )
    run.add_argument("--concurrency", type=int, default=4)
    ret = commands.add_parser("retrieval", help="measure retrieval alone (no model calls)")
    ret.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="SETTING=VALUE",
        help="override an AI-service retrieval setting, e.g. hybrid=false",
    )
    ret.add_argument("--json", type=Path, help="also write the summary here")
    ret.add_argument(
        "--questions",
        choices=("golden", "multi-hop", "all"),
        default="golden",
        help="the main golden set, the multi-hop questions, or both",
    )
    cost = commands.add_parser(
        "costs", help="cost per question and latency with and without the cache and fast model"
    )
    cost.add_argument("--asks", type=int, default=300, help="questions in the workload")
    cost.add_argument("--json", type=Path, help="also write the report here")
    cost.add_argument("--redis", default="localhost:6379", help="host:port of a Redis 8")
    cmp = commands.add_parser("compare", help="compare a report with a baseline")
    cmp.add_argument("base", type=Path)
    cmp.add_argument("head", type=Path)
    cmp.add_argument("--max-drop", type=float, default=3.0)
    cmp.add_argument("--output", type=Path, help="also write the table here")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for noisy in (
        "httpx",
        "httpx2",
        "docling",
        "RapidOCR",
        "sentence_transformers",
        "huggingface_hub",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    match args.command:
        case "check":
            return _check()
        case "graph":
            return _graph()
        case "generate":
            return _generate(args)
        case "review":
            review.run(everything=args.all)
            return 0
        case "run":
            return _run(args)
        case "retrieval":
            return _retrieval(args)
        case "costs":
            return _costs(args)
        case "compare":
            from atlas_eval import report

            comparison = report.compare(
                report.read(args.base), report.read(args.head), args.max_drop
            )
            print(comparison.table)
            if args.output:
                args.output.write_text(comparison.table + "\n")
            return 1 if comparison.failed else 0
    return 2


def _check() -> int:
    candidates, accepted = golden.load(golden.CANDIDATES), golden.load(golden.GOLDEN)
    multi_hop = golden.load(golden.MULTI_HOP)
    found = golden.problems(candidates) + golden.problems(multi_hop)
    if {p.id for p in accepted} != {p.id for p in golden.accepted(candidates)}:
        found.append("golden.jsonl doesn't match the accepted candidates; run the review again")
    for problem in found:
        print(problem, file=sys.stderr)
    by_status = {
        s: sum(p.status == s for p in candidates) for s in ("accepted", "rejected", "candidate")
    }
    print(
        f"{len(candidates)} candidates: {by_status}; {len(multi_hop)} multi-hop questions;"
        f" {len(corpus.load())} corpus documents"
    )
    return 1 if found else 0


def _graph() -> int:
    from atlas_eval import graph, indexing
    from atlas_eval.usage import UsageMeter

    meter = UsageMeter()
    client = indexing.build()
    try:
        extracted = graph.extract(client, meter)
    finally:
        client.close()
    print(f"Extracted {extracted} chunks; {meter.summary()}")
    print(f"Saved in {graph.EXTRACTIONS}; commit it so the graph rebuilds for free.")
    return 0


def _generate(args) -> int:
    from anthropic import Anthropic

    existing = golden.load(golden.CANDIDATES)
    sources = [s for s in corpus.load() if not args.only or s.filename in args.only]
    from atlas_eval.generate import generate

    drafted = generate(Anthropic(), args.model, sources, existing, args.per_section)
    golden.save(golden.CANDIDATES, [*existing, *drafted])
    print(f"Drafted {len(drafted)} candidates; review them with `atlas-eval review`.")
    return 0


def _run(args) -> int:
    from atlas_eval import report
    from atlas_eval.runner import RunConfig, run

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("Set ANTHROPIC_API_KEY to run the evaluation.", file=sys.stderr)
        return 2
    pairs = golden.load(golden.GOLDEN)
    if not pairs:
        print("The golden set is empty: review candidates first.", file=sys.stderr)
        return 2
    if args.sample:
        pairs = golden.sample(pairs, args.sample)
    elif args.limit:
        pairs = pairs[: args.limit]
    config = RunConfig(
        key,
        answer_model=args.answer_model,
        judge_model=args.judge_model,
        concurrency=args.concurrency,
    )
    result = report.summarise(run(pairs, config))
    name = args.name or f"{dt.datetime.now(dt.UTC):%Y%m%d-%H%M%S}-{_commit()}"
    json_path, md_path = report.write(result, name)
    print(report.markdown(result))
    print(f"Wrote {json_path} and {md_path}")
    return 0


def _retrieval(args) -> int:
    import json

    from atlas_eval import indexing
    from atlas_eval import retrieval as bench
    from atlas_eval.runner import (
        RETRIEVAL_SETTINGS,
        graph_for,
        retrieval_settings,
        retriever_for,
    )

    overrides = dict(_setting(item) for item in args.set)
    pairs = {
        "golden": golden.load(golden.GOLDEN),
        "multi-hop": golden.load(golden.MULTI_HOP),
        "all": golden.load(golden.GOLDEN) + golden.load(golden.MULTI_HOP),
    }[args.questions]
    # An embedding model other than the default needs the corpus embedded with it.
    client = indexing.build(
        embedding_model=overrides.get("embedding_model", indexing.DEFAULT_MODEL)
    )
    try:
        with graph_for(client, overrides) as graph:
            retriever = retriever_for(client, overrides, graph)
            retriever.retrieve(indexing.TENANT, "warm-up")  # load the models before timing
            outcomes = bench.measure(pairs, retriever, indexing.TENANT)
    finally:
        client.close()
    settings = retrieval_settings(overrides)
    summary = {
        "settings": {k: getattr(settings, k) for k in RETRIEVAL_SETTINGS},
        "questions": len(outcomes),
        **bench.summarise(outcomes),
        "by_kind": bench.by_kind(outcomes),
    }
    print(json.dumps(summary, indent=2))
    if args.json:
        args.json.write_text(json.dumps(summary, indent=2) + "\n")
    return 0


def _setting(item: str) -> tuple[str, object]:
    key, _, raw = item.partition("=")
    value: object = raw
    if raw.lower() in ("true", "false"):
        value = raw.lower() == "true"
    else:
        for kind in (int, float):
            try:
                value = kind(raw)
                break
            except ValueError:
                pass
    return key, value


def _commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "local"


if __name__ == "__main__":
    sys.exit(main())


def _costs(args) -> int:
    import json

    import redis

    from atlas_eval import costs, indexing

    host, _, port = args.redis.partition(":")
    pairs = golden.load(golden.GOLDEN) + golden.load(golden.MULTI_HOP)
    client = indexing.build()
    try:
        report = costs.measure(
            pairs, client, redis.Redis(host=host, port=int(port or 6379)), args.asks
        )
    finally:
        client.close()
    text = json.dumps(report, indent=2)
    print(text)
    if args.json:
        args.json.write_text(text + "\n")
    return 0
