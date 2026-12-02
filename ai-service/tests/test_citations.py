"""Golden tests for the citation format: what the model writes in, what readers get out."""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from atlas_ai.citations import cite
from atlas_ai.retrieval import Passage

GOLDEN = Path(__file__).parent / "golden" / "citations.json"


def passages(n: int) -> list[Passage]:
    return [
        Passage(
            document_id=f"doc-{i}",
            filename=f"file-{i}.pdf",
            heading_path=("Handbook", f"Part {i}"),
            pages=(i,),
            section_id=f"section-{i}",
            text=f"Excerpt number {i}.",
            score=1.0 - i / 10,
        )
        for i in range(1, n + 1)
    ]


CASES = json.loads(GOLDEN.read_text())


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_citations_match_the_golden_file(case: dict) -> None:
    result = cite(case["model_output"], passages(case["sources"]))

    assert result.text == case["answer"]
    assert [c.number for c in result.citations] == case["cited"]


def test_a_citation_carries_its_source() -> None:
    (citation,) = cite("Leave is 25 days [2].", passages(2)).citations

    assert asdict(citation) == {
        "number": 2,
        "document_id": "doc-2",
        "filename": "file-2.pdf",
        "heading_path": ("Handbook", "Part 2"),
        "pages": (2,),
        "snippet": "Excerpt number 2.",
    }


def test_long_snippets_are_shortened() -> None:
    long = Passage("d", "f.pdf", (), (), None, "word " * 200, 1.0)

    (citation,) = cite("See [1].", [long]).citations

    assert len(citation.snippet) <= 240
    assert citation.snippet.endswith("…")


def test_an_expanded_passage_cites_the_chunk_that_matched() -> None:
    expanded = Passage(
        "d",
        "f.pdf",
        (),
        (),
        "s",
        "Intro. " * 100 + "Staff get 25 days.",
        1.0,
        None,
        "Staff get 25 days.",
    )

    (citation,) = cite("Twenty-five days [1].", [expanded]).citations

    assert citation.snippet == "Staff get 25 days."
