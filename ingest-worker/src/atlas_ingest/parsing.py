"""Turning a file into a structured document, with Docling."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from typing import TYPE_CHECKING, Protocol

from atlas_ingest.chunking import Block

if TYPE_CHECKING:
    from docling_core.types.doc import DoclingDocument

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedDocument:
    """A parsed file: Docling's document as JSON (text with its structure: headings, sections,
    tables, pages), the same content as blocks in reading order for chunking, and a few numbers
    for status and logs."""

    page_count: int
    text_length: int
    docling_json: bytes
    blocks: tuple[Block, ...] = ()


class UnparseableDocumentError(Exception):
    """The file is corrupt, or not really in the format its name claims. Retrying won't help."""


class DocumentParser(Protocol):
    def parse(self, filename: str, data: bytes) -> ParsedDocument: ...


class DoclingParser:
    """Parses PDF, DOCX and HTML with Docling.

    PDFs go through Docling's layout model (headings, reading order, tables); DOCX and HTML are
    read from their markup. The converter loads its models once and is reused for every file.
    """

    def __init__(self, ocr: bool = False) -> None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        pdf_options = PdfPipelineOptions(do_ocr=ocr, do_table_structure=True)
        self._converter = DocumentConverter(
            allowed_formats=[InputFormat.PDF, InputFormat.DOCX, InputFormat.HTML],
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_options)},
        )

    def parse(self, filename: str, data: bytes) -> ParsedDocument:
        from docling.datamodel.base_models import ConversionStatus, DocumentStream

        try:
            result = self._converter.convert(
                DocumentStream(name=filename, stream=BytesIO(data)), raises_on_error=False
            )
        except Exception as error:  # Docling raises assorted errors for unreadable input.
            raise UnparseableDocumentError(f"{filename}: {error}") from error
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            reasons = "; ".join(e.error_message for e in result.errors) or result.status.value
            raise UnparseableDocumentError(f"{filename}: {reasons}")
        document = result.document
        text = document.export_to_text()
        if not text.strip():
            raise UnparseableDocumentError(f"{filename}: no text found")
        return ParsedDocument(
            page_count=document.num_pages(),
            text_length=len(text),
            docling_json=document.model_dump_json().encode(),
            blocks=tuple(blocks_of(document)),
        )


def blocks_of(document: "DoclingDocument") -> Iterable[Block]:
    """The document's body as headings, text and tables, in reading order. Page headers and
    footers, pictures and captions are left out; a table becomes Markdown."""
    from docling_core.types.doc import DocItemLabel, SectionHeaderItem, TableItem, TextItem

    for item, _ in document.iterate_items():
        page = item.prov[0].page_no if getattr(item, "prov", None) else None
        if isinstance(item, SectionHeaderItem):
            yield Block("heading", item.text, page, level=item.level)
        elif isinstance(item, TableItem):
            yield Block("table", item.export_to_markdown(doc=document), page)
        elif isinstance(item, TextItem):
            if item.label == DocItemLabel.TITLE:
                yield Block("heading", item.text, page, level=0)
            elif item.label != DocItemLabel.CAPTION:
                yield Block("text", item.text, page)
