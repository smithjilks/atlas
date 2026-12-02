"""The evaluation corpus: Markdown sources in eval/corpus, rendered to the format each one names
(PDF, Word or HTML) so the worker parses them the way it parses real uploads.

Each source starts with a small header:

    ---
    title: Travel and expenses policy
    format: pdf
    ---

The body uses headings (#, ##, ###), paragraphs, bullet and numbered lists, and pipe tables.
Rendering is deterministic (fixed metadata dates), so a document's content hash only changes
when its text does.
"""

import datetime as dt
import html
import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import markdown
from docx import Document as WordDocument
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

Format = Literal["pdf", "docx", "html"]
CORPUS_DIR = Path(__file__).resolve().parents[2] / "corpus"
_FIXED_DATE = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "html": "text/html",
}


@dataclass(frozen=True)
class Source:
    slug: str
    title: str
    format: Format
    body: str

    @property
    def filename(self) -> str:
        return f"{self.slug}.{self.format}"

    @property
    def content_type(self) -> str:
        return _CONTENT_TYPES[self.format]


@dataclass(frozen=True)
class Heading:
    level: int
    text: str


@dataclass(frozen=True)
class Para:
    text: str


@dataclass(frozen=True)
class ListBlock:
    ordered: bool
    items: tuple[str, ...]


@dataclass(frozen=True)
class TableBlock:
    rows: tuple[tuple[str, ...], ...]  # the first row is the header


Block = Heading | Para | ListBlock | TableBlock


def load(directory: Path = CORPUS_DIR) -> list[Source]:
    return [read(path) for path in sorted(directory.glob("*.md"))]


def read(path: Path) -> Source:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise ValueError(f"{path.name} has no header")
    header = dict(line.split(":", 1) for line in match.group(1).splitlines() if line.strip())
    header = {k.strip(): v.strip() for k, v in header.items()}
    fmt = header.get("format", "html")
    if fmt not in _CONTENT_TYPES:
        raise ValueError(f"{path.name}: unknown format {fmt!r}")
    return Source(path.stem, header["title"], fmt, text[match.end() :].strip())  # type: ignore[arg-type]


def blocks(body: str) -> list[Block]:
    """The Markdown body as blocks; inline emphasis is dropped."""
    out: list[Block] = []
    lines = body.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
        elif heading := re.match(r"(#{1,3}) (.+)", line):
            out.append(Heading(len(heading.group(1)), _plain(heading.group(2))))
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = tuple(_plain(c.strip()) for c in lines[i].strip().strip("|").split("|"))
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            out.append(TableBlock(tuple(rows)))
        elif re.match(r"(- |\d+\. )", line):
            ordered = line[0].isdigit()
            items = []
            while i < len(lines) and re.match(r"(- |\d+\. )", lines[i]):
                items.append(_plain(re.sub(r"^(- |\d+\. )", "", lines[i].strip())))
                i += 1
            out.append(ListBlock(ordered, tuple(items)))
        else:
            para = []
            while (
                i < len(lines)
                and lines[i].strip()
                and not re.match(r"(#{1,3} |\||- |\d+\. )", lines[i])
            ):
                para.append(lines[i].strip())
                i += 1
            out.append(Para(_plain(" ".join(para))))
    return out


def plain_text(source: Source) -> str:
    """The document's text without Markdown, for checking quotes against it."""
    parts: list[str] = [source.title]
    for block in blocks(source.body):
        match block:
            case Heading(text=text) | Para(text=text):
                parts.append(text)
            case ListBlock(items=items):
                parts.extend(items)
            case TableBlock(rows=rows):
                parts.extend(" ".join(row) for row in rows)
    return "\n".join(parts)


def render(source: Source) -> bytes:
    match source.format:
        case "html":
            return _html(source)
        case "docx":
            return _docx(source)
        case "pdf":
            return _pdf(source)


def _plain(text: str) -> str:
    return re.sub(r"(\*\*|__|\*|`)", "", text)


def _html(source: Source) -> bytes:
    body = markdown.markdown(source.body, extensions=["tables"])
    title = html.escape(source.title)
    return (
        f'<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><title>{title}</title>'
        f"</head>\n<body>\n<h1>{title}</h1>\n{body}\n</body>\n</html>\n"
    ).encode()


def _docx(source: Source) -> bytes:
    document = WordDocument()
    properties = document.core_properties
    properties.title = source.title
    properties.author = "Larkspur Logistics"
    properties.created = properties.modified = _FIXED_DATE.replace(tzinfo=None)
    document.add_heading(source.title, level=0)
    for block in blocks(source.body):
        match block:
            case Heading(level=level, text=text):
                document.add_heading(text, level=level)
            case Para(text=text):
                document.add_paragraph(text)
            case ListBlock(ordered=ordered, items=items):
                style = "List Number" if ordered else "List Bullet"
                for item in items:
                    document.add_paragraph(item, style=style)
            case TableBlock(rows=rows):
                table = document.add_table(rows=len(rows), cols=len(rows[0]))
                table.style = "Table Grid"
                for r, row in enumerate(rows):
                    for c, cell in enumerate(row):
                        table.cell(r, c).text = cell
    out = io.BytesIO()
    document.save(out)
    return _fixed_zip_times(out.getvalue())


def _fixed_zip_times(data: bytes) -> bytes:
    """A .docx is a zip whose entries carry the time they were written; pin them."""
    fixed = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(fixed, "w") as target:
        for entry in source.infolist():
            info = zipfile.ZipInfo(entry.filename, date_time=_FIXED_DATE.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, source.read(entry))
    return fixed.getvalue()


def _pdf(source: Source) -> bytes:
    rl_config.invariant = 1  # no creation date or random id: the same text gives the same bytes
    styles = getSampleStyleSheet()
    story: list = [Paragraph(html.escape(source.title), styles["Title"])]
    for block in blocks(source.body):
        match block:
            case Heading(level=level, text=text):
                story.append(Paragraph(html.escape(text), styles[f"Heading{level}"]))
            case Para(text=text):
                story.append(Paragraph(html.escape(text), styles["BodyText"]))
            case ListBlock(ordered=ordered, items=items):
                story.append(
                    ListFlowable(
                        [ListItem(Paragraph(html.escape(i), styles["BodyText"])) for i in items],
                        bulletType="1" if ordered else "bullet",
                    )
                )
            case TableBlock(rows=rows):
                cells = [
                    [Paragraph(html.escape(c), styles["BodyText"]) for c in row] for row in rows
                ]
                table = Table(cells, repeatRows=1)
                table.setStyle(
                    TableStyle(
                        [
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    )
                )
                story.append(table)
        story.append(Spacer(1, 4))
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, title=source.title, author="Larkspur Logistics").build(
        story
    )
    return out.getvalue()


def sections(source: Source) -> Iterator[tuple[str, str]]:
    """(heading path, text) for each section, for writing questions one section at a time."""
    path: list[str] = []
    text: list[str] = []
    for block in blocks(source.body):
        if isinstance(block, Heading):
            if text:
                yield " > ".join(path) or source.title, "\n".join(text)
                text = []
            path = [*path[: block.level - 1], block.text]
        else:
            match block:
                case Para(text=t):
                    text.append(t)
                case ListBlock(items=items, ordered=ordered):
                    text.extend(
                        f"{n}. {i}" if ordered else f"- {i}" for n, i in enumerate(items, 1)
                    )
                case TableBlock(rows=rows):
                    text.extend(" | ".join(row) for row in rows)
    if text:
        yield " > ".join(path) or source.title, "\n".join(text)
