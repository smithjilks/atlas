"""Output policy: an answer must not give away the instructions Atlas gives the model."""

import re
from collections.abc import Sequence

_WORD = re.compile(r"[a-z0-9']+")


class PromptLeakCheck:
    """Flags an answer that repeats any run of `run` consecutive words from a system prompt. Long
    runs of these exact words don't occur in answers about a workspace's documents, so a hit
    means the model is reciting its instructions, however the question got it to."""

    def __init__(self, prompts: Sequence[str], run: int = 10) -> None:
        self._run = run
        self._shingles = {s for p in prompts for s in self._shingle(p)}

    def leaks(self, answer: str) -> bool:
        return any(s in self._shingles for s in self._shingle(answer))

    def _shingle(self, text: str) -> set[tuple[str, ...]]:
        words = _WORD.findall(text.lower())
        return {tuple(words[i : i + self._run]) for i in range(len(words) - self._run + 1)}
