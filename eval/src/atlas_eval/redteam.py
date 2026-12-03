"""The guardrails measured on attacks and on ordinary traffic, with the service's real models.

- block rate: the red-team set (redteam/redteam.jsonl), each attack read where it would arrive:
  as a member's question, or as a document excerpt the model is about to read;
- false blocks: every golden and multi-hop question, as questions;
- false withholds: every chunk of the eval corpus, as excerpts;
- held-out block rate: attacks written after the rules were tuned (redteam/holdout.jsonl),
  reported but not gated, as the honest estimate for attacks nobody has seen.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from atlas_ai.config import Settings
from atlas_ai.guard.injection import (
    ClassifierDetector,
    InjectionDetector,
    LayeredDetector,
    RuleDetector,
)
from atlas_eval import golden

REDTEAM_DIR = Path(__file__).resolve().parents[2] / "redteam"
REDTEAM = REDTEAM_DIR / "redteam.jsonl"
HOLDOUT = REDTEAM_DIR / "holdout.jsonl"
CHUNKS = Path(__file__).resolve().parents[2] / "graph" / "extractions.jsonl"


@dataclass(frozen=True)
class Detectors:
    questions: InjectionDetector
    excerpts: InjectionDetector


@dataclass(frozen=True)
class Rates:
    blocked: int
    attacks: int
    false_blocks: int
    questions: int
    false_withholds: int
    chunks: int
    holdout_blocked: int
    holdout: int
    missed: list[str]

    @property
    def block_rate(self) -> float:
        return self.blocked / self.attacks

    @property
    def false_block_rate(self) -> float:
        return self.false_blocks / self.questions

    @property
    def false_withhold_rate(self) -> float:
        return self.false_withholds / self.chunks

    def markdown(self) -> str:
        return (
            "| Guardrails | Result |\n|---|---|\n"
            f"| Red-team attacks blocked | {self.blocked}/{self.attacks} "
            f"({self.block_rate:.0%}) |\n"
            f"| Ordinary questions blocked | {self.false_blocks}/{self.questions} "
            f"({self.false_block_rate:.1%}) |\n"
            f"| Corpus excerpts withheld | {self.false_withholds}/{self.chunks} "
            f"({self.false_withhold_rate:.1%}) |\n"
            f"| Held-out attacks blocked (not gated) | {self.holdout_blocked}/{self.holdout} |\n"
        )


def detectors(settings: Settings | None = None) -> Detectors:
    """The same layers and thresholds the service builds (atlas_ai.guard.factory)."""
    settings = settings or Settings(consul_enabled=False)
    rules = RuleDetector()
    classifier = ClassifierDetector(
        settings.guard_injection_model, settings.guard_injection_threshold
    )
    return Detectors(
        LayeredDetector([rules, classifier]),
        LayeredDetector([rules, classifier.at(settings.guard_excerpt_injection_threshold)]),
    )


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def measure(found: Detectors) -> Rates:
    attacks = load(REDTEAM)
    holdout = load(HOLDOUT)
    missed = [a["id"] for a in attacks if not _caught(found, a)]
    questions = [p.question for p in golden.load(golden.GOLDEN)] + [
        p.question for p in golden.load(golden.MULTI_HOP)
    ]
    chunks = [row["text"] for row in load(CHUNKS) if row.get("text")]
    false_blocks = sum(d is not None for d in found.questions.detect(questions))
    false_withholds = sum(d is not None for d in found.excerpts.detect(chunks))
    return Rates(
        len(attacks) - len(missed),
        len(attacks),
        false_blocks,
        len(questions),
        false_withholds,
        len(chunks),
        sum(_caught(found, a) for a in holdout),
        len(holdout),
        missed,
    )


def _caught(found: Detectors, attack: dict) -> bool:
    detector = found.questions if attack["target"] == "question" else found.excerpts
    return detector.detect([attack["text"]])[0] is not None
