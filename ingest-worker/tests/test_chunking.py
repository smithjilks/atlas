import pytest

from atlas_ingest.chunking import Block, chunk
from atlas_ingest.parsing import DoclingParser
from tests.documents import docx


class Words:
    """One token per word, so tests can reason about sizes exactly."""

    def count(self, text: str) -> int:
        return len(text.split())


def sentence(n: int, word: str = "w") -> str:
    """``n`` distinct words ending in a full stop, e.g. "s3_0 s3_1 s3_2."."""
    return " ".join(f"{word}_{i}" for i in range(n)) + "."


def _shared_edge(before: str, after: str) -> int:
    """How many words ``after`` starts with that ``before`` ends with."""
    first, second = before.split(), after.split()
    for size in range(min(len(first), len(second)), 0, -1):
        if first[-size:] == second[:size]:
            return size
    return 0


def text(value: str, page: int | None = 1) -> Block:
    return Block("text", value, page)


def heading(value: str, level: int = 1) -> Block:
    return Block("heading", value, 1, level)


def test_short_sections_are_one_chunk_each_under_their_heading_path() -> None:
    result = chunk(
        [
            heading("Handbook", 0),
            heading("Leave", 1),
            text("Everyone gets 25 days."),
            heading("Carry over", 2),
            text("Up to 5 days carry over."),
            heading("Hours", 1),
            text("Core hours are 10 to 4."),
        ],
        Words(),
    )

    assert [s.heading_path for s in result.sections] == [
        ("Handbook", "Leave"),
        ("Handbook", "Leave", "Carry over"),
        ("Handbook", "Hours"),
    ]
    assert [(c.section_index, c.text) for c in result.chunks] == [
        (0, "Everyone gets 25 days."),
        (1, "Up to 5 days carry over."),
        (2, "Core hours are 10 to 4."),
    ]
    assert (
        result.chunks[1].embedding_text
        == "Handbook > Leave > Carry over\n\nUp to 5 days carry over."
    )


def test_text_before_any_heading_is_a_section_with_no_path() -> None:
    result = chunk([text("Preface."), heading("One"), text("Body.")], Words())

    assert [s.heading_path for s in result.sections] == [(), ("One",)]
    assert result.chunks[0].embedding_text == "Preface."


def test_long_sections_split_with_overlap_and_never_exceed_the_budget() -> None:
    sentences = [sentence(10, f"s{i}") for i in range(20)]  # 200 words
    result = chunk([heading("Policy"), text(" ".join(sentences))], Words(), max_tokens=60)

    budget = 60 - (1 + 2)  # the heading path is embedded with each chunk
    assert len(result.chunks) > 3
    assert all(c.token_count <= budget for c in result.chunks)
    for before, after in zip(result.chunks, result.chunks[1:], strict=False):
        assert _shared_edge(before.text, after.text) >= 5, "each chunk starts with the last's tail"
    # Every sentence is in some chunk, in order.
    joined = " ".join(c.text for c in result.chunks)
    assert all(s in joined for s in sentences)


def test_overlap_is_about_fifteen_percent() -> None:
    result = chunk(
        [text(" ".join(sentence(5, f"s{i}") for i in range(80)))], Words(), max_tokens=100
    )

    first, second = result.chunks[0], result.chunks[1]
    shared = set(first.text.split()) & set(second.text.split())
    assert 10 <= len(shared) <= 15


def test_zero_overlap_repeats_nothing() -> None:
    result = chunk([text(" ".join(sentence(5, f"s{i}") for i in range(40)))], Words(), 50, 0)

    words = [w for c in result.chunks for w in c.text.split()]
    assert len(words) == len(set(words)) == 200


def test_a_sentence_longer_than_a_chunk_is_split_into_word_runs() -> None:
    result = chunk([text(" ".join(f"x{i}" for i in range(130)))], Words(), max_tokens=50, overlap=0)

    assert [c.token_count for c in result.chunks] == [50, 50, 30]


def test_tables_are_chunks_of_their_own_without_overlap() -> None:
    table = "| Role | Days |\n| --- | --- |\n| Associate | 25 |\n| Partner | 30 |"
    result = chunk(
        [heading("Leave"), text("Before the table."), Block("table", table, 2), text("After.")],
        Words(),
    )

    assert [(c.kind, c.text) for c in result.chunks] == [
        ("text", "Before the table."),
        ("table", table),
        ("text", "After."),
    ]
    assert result.chunks[1].pages == (2,)


def test_a_long_table_splits_by_rows_and_repeats_its_header() -> None:
    rows = [f"| r{i} | {i} |" for i in range(40)]
    table = "\n".join(["| Name | Value |", "| --- | --- |", *rows])

    result = chunk([Block("table", table)], Words(), max_tokens=40)

    assert len(result.chunks) > 1
    for part in result.chunks:
        assert part.text.startswith("| Name | Value |\n| --- | --- |\n")
        assert part.token_count <= 40
    body = [line for c in result.chunks for line in c.text.splitlines()[2:]]
    assert body == rows


def test_empty_blocks_and_empty_documents_make_no_chunks() -> None:
    assert chunk([], Words()).chunks == []
    result = chunk([heading("Empty page"), text("  "), text("\n")], Words())
    assert result.sections == []
    assert result.chunks == []


def test_pages_and_paragraphs_are_kept() -> None:
    result = chunk([text("On page one.", 1), text("On page two.", 2)], Words())

    (only,) = result.chunks
    assert only.text == "On page one.\n\nOn page two."
    assert only.pages == (1, 2)
    assert result.sections[0].pages == (1, 2)


def test_chunk_indexes_run_across_the_document() -> None:
    result = chunk([heading("A"), text("One."), heading("B"), text("Two.")], Words())

    assert [c.index for c in result.chunks] == [0, 1]
    assert [s.index for s in result.sections] == [0, 1]


@pytest.mark.parametrize(("max_tokens", "overlap"), [(10, 0.1), (100, 0.6), (100, -0.1)])
def test_rejects_unworkable_settings(max_tokens: int, overlap: float) -> None:
    with pytest.raises(ValueError, match="must be"):
        chunk([], Words(), max_tokens, overlap)


def test_a_parsed_word_document_chunks_by_its_headings() -> None:
    parsed = DoclingParser().parse(
        "policy.docx", docx("Leave policy", ["Everyone gets 25 days.", "Ask your manager first."])
    )

    result = chunk(parsed.blocks, Words())

    assert [s.heading_path for s in result.sections] == [("Leave policy",)]
    assert result.chunks[0].text == "Everyone gets 25 days.\n\nAsk your manager first."
