from atlas_eval import corpus


def test_every_document_renders_the_same_bytes_each_time() -> None:
    sources = corpus.load()
    assert len(sources) >= 25
    assert {s.format for s in sources} == {"pdf", "docx", "html"}
    for source in sources:
        assert corpus.render(source) == corpus.render(source), source.filename


def test_markdown_blocks_become_headings_lists_and_tables() -> None:
    body = "# Pay\n\nPaid on the **25th**.\n\n- one\n- two\n\n| A | B |\n|---|---|\n| 1 | 2 |"
    assert corpus.blocks(body) == [
        corpus.Heading(1, "Pay"),
        corpus.Para("Paid on the 25th."),
        corpus.ListBlock(False, ("one", "two")),
        corpus.TableBlock((("A", "B"), ("1", "2"))),
    ]


def test_sections_carry_their_heading_path() -> None:
    source = corpus.Source("x", "X", "html", "# Leave\n\nText.\n\n## Carry over\n\nFive days.")
    assert list(corpus.sections(source)) == [
        ("Leave", "Text."),
        ("Leave > Carry over", "Five days."),
    ]
