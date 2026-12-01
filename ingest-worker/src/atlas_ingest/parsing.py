"""Turning a file into a structured document, with Docling."""

import logging
from dataclasses import dataclass
from io import BytesIO
from typing import Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedDocument:
    """A parsed file: Docling's document as JSON (text with its structure: headings, sections,
    tables, pages), plus a few numbers for status and logs."""

    page_count: int
    text_length: int
    docling_json: bytes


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
        )
