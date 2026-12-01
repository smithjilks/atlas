"""Docling on real (small) files. PDFs go through Docling's layout model, which is downloaded on
first use and cached under ~/.cache/huggingface."""

import json

import pytest

from atlas_ingest.parsing import DoclingParser, UnparseableDocumentError
from tests.documents import docx, pdf


@pytest.fixture(scope="module")
def parser() -> DoclingParser:
    return DoclingParser()


def texts(docling_json: bytes) -> list[str]:
    return [item["text"] for item in json.loads(docling_json)["texts"]]


def test_parses_html_headings_and_paragraphs(parser: DoclingParser) -> None:
    html = b"<html><body><h1>Leave policy</h1><p>Everyone gets 25 days.</p></body></html>"

    parsed = parser.parse("policy.html", html)

    assert "Leave policy" in texts(parsed.docling_json)
    assert "Everyone gets 25 days." in texts(parsed.docling_json)
    assert parsed.text_length > 0


def test_parses_docx(parser: DoclingParser) -> None:
    data = docx("Onboarding", ["Bring your passport.", "Lunch is at noon."])

    parsed = parser.parse("onboarding.docx", data)

    assert {"Onboarding", "Bring your passport.", "Lunch is at noon."} <= set(
        texts(parsed.docling_json)
    )


def test_parses_pdf_pages(parser: DoclingParser) -> None:
    data = pdf(["Quarterly report", "Revenue grew in every region."])

    parsed = parser.parse("report.pdf", data)

    assert parsed.page_count == 1
    joined = " ".join(texts(parsed.docling_json))
    assert "Quarterly report" in joined
    assert "Revenue grew in every region." in joined


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("corrupt.pdf", b"%PDF-1.4\nthis is not really a pdf"),
        ("random.pdf", bytes(range(256)) * 4),
        ("corrupt.docx", b"PK\x03\x04 not a zip"),
        ("empty.html", b"<html><body></body></html>"),
    ],
)
def test_unreadable_files_are_unparseable(
    parser: DoclingParser, filename: str, data: bytes
) -> None:
    with pytest.raises(UnparseableDocumentError):
        parser.parse(filename, data)
