"""Structure-aware chunking: sections from the document's headings, chunks within each section.

A section is the text under one heading, down to the next heading of the same or a higher level.
Chunks never cross a section boundary, so each one is about one topic and can point back to its
section (the "parent") when more context is needed. Within a section, paragraphs and sentences are
packed into chunks of up to ``max_tokens``, and each chunk repeats the last ~``overlap`` of the one
before it, so a sentence near a boundary is still found with its context. Tables are chunks of
their own and never overlap; a table too long for one chunk is split by rows, repeating its header.

Token counts come from the embedding model's tokenizer and include the heading path that is
embedded with each chunk, so no chunk is silently truncated by the model.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

BlockKind = Literal["heading", "text", "table"]


class Tokenizer(Protocol):
    def count(self, text: str) -> int:
        """How many tokens the embedding model sees for ``text``."""
        ...


@dataclass(frozen=True)
class Block:
    """One piece of a parsed document, in reading order."""

    kind: BlockKind
    text: str
    page: int | None = None
    # Heading depth, 1 for a top-level heading; 0 for a document title.
    level: int = 1


@dataclass(frozen=True)
class Section:
    index: int
    heading_path: tuple[str, ...]
    text: str
    pages: tuple[int, ...]


@dataclass(frozen=True)
class Chunk:
    index: int
    section_index: int
    kind: Literal["text", "table"]
    text: str
    heading_path: tuple[str, ...]
    pages: tuple[int, ...]
    token_count: int

    @property
    def embedding_text(self) -> str:
        return embedding_text(self.heading_path, self.text)


def embedding_text(heading_path: Sequence[str], text: str) -> str:
    """What gets embedded: the heading path, then the chunk, so the topic travels with it."""
    if not heading_path:
        return text
    return " > ".join(heading_path) + "\n\n" + text


@dataclass(frozen=True)
class Chunked:
    sections: list[Section]
    chunks: list[Chunk]


@dataclass
class _Piece:
    text: str
    tokens: int
    page: int | None
    # How the piece joins the one before it: a new paragraph or the same one.
    new_paragraph: bool


@dataclass
class _OpenSection:
    heading_path: tuple[str, ...]
    blocks: list[Block] = field(default_factory=list)


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=\S)")


def chunk(
    blocks: Iterable[Block],
    tokenizer: Tokenizer,
    max_tokens: int = 500,
    overlap: float = 0.15,
) -> Chunked:
    if max_tokens < 32:
        raise ValueError("max_tokens must be at least 32")
    if not 0 <= overlap < 0.5:
        raise ValueError("overlap must be between 0 and 0.5")
    sections: list[Section] = []
    chunks: list[Chunk] = []
    for open_section in _sections(blocks):
        if not open_section.blocks:
            continue
        section_index = len(sections)
        sections.append(_close(section_index, open_section))
        for kind, text, pages, tokens in _Packer(
            open_section, tokenizer, max_tokens, overlap
        ).chunks():
            chunks.append(
                Chunk(
                    index=len(chunks),
                    section_index=section_index,
                    kind=kind,
                    text=text,
                    heading_path=open_section.heading_path,
                    pages=pages,
                    token_count=tokens,
                )
            )
    return Chunked(sections, chunks)


def _sections(blocks: Iterable[Block]) -> Iterable[_OpenSection]:
    """Splits the blocks at each heading; a heading's path is the headings it sits under."""
    stack: list[tuple[int, str]] = []
    current = _OpenSection(())
    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if block.kind == "heading":
            yield current
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, _one_line(text)))
            current = _OpenSection(tuple(title for _, title in stack))
        else:
            current.blocks.append(Block(block.kind, text, block.page, block.level))
    yield current


def _close(index: int, section: _OpenSection) -> Section:
    return Section(
        index=index,
        heading_path=section.heading_path,
        text="\n\n".join(block.text for block in section.blocks),
        pages=_pages(block.page for block in section.blocks),
    )


class _Packer:
    """Packs one section's blocks into chunks."""

    def __init__(
        self, section: _OpenSection, tokenizer: Tokenizer, max_tokens: int, overlap: float
    ) -> None:
        self._section = section
        self._tokenizer = tokenizer
        context = " > ".join(section.heading_path)
        # Room left for the chunk once the heading path that is embedded with it is counted.
        self._budget = max(16, max_tokens - (tokenizer.count(context) + 2 if context else 0))
        self._overlap = int(self._budget * overlap)

    def chunks(self) -> Iterable[tuple[Literal["text", "table"], str, tuple[int, ...], int]]:
        window: list[_Piece] = []
        fresh = 0  # pieces in the window that no earlier chunk has
        for block in self._section.blocks:
            if block.kind == "table":
                if fresh:
                    yield self._emit("text", window)
                window, fresh = [], 0
                for rows in self._table_parts(block):
                    yield "table", rows, _pages([block.page]), self._tokenizer.count(rows)
                continue
            for piece in self._pieces(block):
                if window and _tokens(window) + piece.tokens > self._budget:
                    if fresh:
                        yield self._emit("text", window)
                    window = self._tail(window)
                    fresh = 0
                    while window and _tokens(window) + piece.tokens > self._budget:
                        window.pop(0)
                window.append(piece)
                fresh += 1
        if fresh:
            yield self._emit("text", window)

    def _emit(self, kind, window: Sequence[_Piece]):
        text = _join(window)
        return kind, text, _pages(piece.page for piece in window), self._tokenizer.count(text)

    def _tail(self, window: list[_Piece]) -> list[_Piece]:
        """The end of a chunk, up to the overlap, to start the next one with: whole sentences
        where they fit, otherwise the last words of the final sentence."""
        tail: list[_Piece] = []
        total = 0
        for piece in reversed(window):
            if total + piece.tokens > self._overlap:
                break
            tail.insert(0, piece)
            total += piece.tokens
        if tail or not window or self._overlap == 0:
            return tail
        last = window[-1]
        words: list[str] = []
        for word in reversed(last.text.split()):
            candidate = " ".join([word, *words])
            if self._tokenizer.count(candidate) > self._overlap:
                break
            words.insert(0, word)
        if not words:
            return []
        text = " ".join(words)
        return [_Piece(text, self._tokenizer.count(text), last.page, last.new_paragraph)]

    def _pieces(self, block: Block) -> Iterable[_Piece]:
        """A paragraph as sentences; a sentence too long for a chunk as runs of words."""
        first = True
        for sentence in _SENTENCE_END.split(block.text):
            tokens = self._tokenizer.count(sentence)
            if tokens <= self._budget:
                yield _Piece(sentence, tokens, block.page, first)
                first = False
                continue
            for words in self._word_runs(sentence):
                yield _Piece(words, self._tokenizer.count(words), block.page, first)
                first = False

    def _word_runs(self, sentence: str) -> Iterable[str]:
        run: list[str] = []
        for word in sentence.split():
            candidate = " ".join([*run, word])
            if run and self._tokenizer.count(candidate) > self._budget:
                yield " ".join(run)
                run = [word]
            else:
                run.append(word)
        if run:
            yield " ".join(run)

    def _table_parts(self, block: Block) -> Iterable[str]:
        """The table whole, or runs of rows under its header (markdown: header and rule)."""
        if self._tokenizer.count(block.text) <= self._budget:
            yield block.text
            return
        lines = block.text.splitlines()
        header, rows = lines[:2], lines[2:]
        part: list[str] = []
        for row in rows:
            candidate = "\n".join([*header, *part, row])
            if part and self._tokenizer.count(candidate) > self._budget:
                yield "\n".join([*header, *part])
                part = [row]
            else:
                part.append(row)
        if part:
            yield "\n".join([*header, *part])


def _tokens(window: Sequence[_Piece]) -> int:
    return sum(piece.tokens for piece in window)


def _join(window: Sequence[_Piece]) -> str:
    text = ""
    for i, piece in enumerate(window):
        if i == 0:
            text = piece.text
        else:
            text += ("\n\n" if piece.new_paragraph else " ") + piece.text
    return text


def _pages(pages: Iterable[int | None]) -> tuple[int, ...]:
    return tuple(sorted({page for page in pages if page is not None}))


def _one_line(text: str) -> str:
    return " ".join(text.split())
