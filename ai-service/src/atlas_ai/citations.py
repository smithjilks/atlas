"""Turning the model's [n] markers into citations of the sources they point at."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from atlas_ai.retrieval import Passage

# [1], [1, 3], [1][3], [1-2]; the model is asked for [n] but variations are common.
_MARKER = re.compile(r"\[(\d+(?:\s*(?:,|-|\u2013)\s*\d+)*)\]")
_RUN = re.compile(r"(?:\[\d+\]){2,}")
_ONE = re.compile(r"\[\d+\]")
_SNIPPET_LENGTH = 240


@dataclass(frozen=True)
class Citation:
    number: int
    document_id: str
    filename: str
    heading_path: tuple[str, ...]
    pages: tuple[int, ...]
    snippet: str

    def to_json(self) -> dict:
        """The shape the API returns and core stores."""
        return {
            "number": self.number,
            "documentId": self.document_id,
            "filename": self.filename,
            "headingPath": list(self.heading_path),
            "pages": list(self.pages),
            "snippet": self.snippet,
        }


@dataclass(frozen=True)
class CitedAnswer:
    text: str
    citations: list[Citation]


def cite(text: str, passages: Sequence[Passage]) -> CitedAnswer:
    """Keeps markers that name a real source, normalised to [n]; drops the rest, so the reader
    never sees a citation that leads nowhere. Citations are listed in order of first use."""
    used: dict[int, Citation] = {}

    def replace(match: re.Match[str]) -> str:
        numbers = [n for n in _numbers(match.group(1)) if 1 <= n <= len(passages)]
        for n in numbers:
            used.setdefault(n, _citation(n, passages[n - 1]))
        return "".join(f"[{n}]" for n in dict.fromkeys(numbers))

    cleaned = _MARKER.sub(replace, text)
    cleaned = _RUN.sub(lambda run: "".join(dict.fromkeys(_ONE.findall(run.group(0)))), cleaned)
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return CitedAnswer(cleaned, list(used.values()))


def _numbers(group: str) -> list[int]:
    numbers: list[int] = []
    for part in re.split(r"\s*,\s*", group):
        bounds = re.split(r"\s*[-\u2013]\s*", part)
        if len(bounds) == 2:
            start, end = int(bounds[0]), int(bounds[1])
            if start <= end <= start + 20:
                numbers.extend(range(start, end + 1))
        else:
            numbers.append(int(bounds[0]))
    return numbers


def _citation(number: int, passage: Passage) -> Citation:
    # The snippet shows the chunk that was matched, even when the model read its whole section.
    words = " ".join((passage.matched_text or passage.text).split())
    snippet = (
        words if len(words) <= _SNIPPET_LENGTH else words[: _SNIPPET_LENGTH - 1].rstrip() + "…"
    )
    return Citation(
        number, passage.document_id, passage.filename, passage.heading_path, passage.pages, snippet
    )
