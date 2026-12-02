"""Rewriting follow-ups into standalone questions."""

from atlas_ai.followups import REWRITE_PROMPT, standalone_question
from atlas_ai.models import Completion, Message


class Rewriter:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[tuple] = []

    def complete(self, system, messages) -> Completion:
        self.calls.append((system, messages))
        return Completion(self.reply, "m")


HISTORY = [
    Message("user", "What is the hotel limit?"),
    Message("assistant", "180 euros a night [1][2]."),
]


def test_without_history_the_question_is_unchanged_and_the_model_isnt_called() -> None:
    model = Rewriter("anything")

    assert standalone_question(model, [], "And in London?") == "And in London?"
    assert model.calls == []


def test_the_rewrite_sees_the_history_without_citation_markers() -> None:
    model = Rewriter('"What is the hotel limit in London?"')

    question = standalone_question(model, HISTORY, "And in London?")

    assert question == "What is the hotel limit in London?"
    system, messages = model.calls[0]
    assert system == REWRITE_PROMPT
    assert messages[0].content == (
        "<conversation>\nMember: What is the hotel limit?\nAtlas: 180 euros a night.\n"
        "</conversation>\n\nFollow-up question: And in London?"
    )


def test_an_empty_or_rambling_rewrite_falls_back_to_the_question() -> None:
    assert standalone_question(Rewriter("  "), HISTORY, "And in London?") == "And in London?"
    assert standalone_question(Rewriter("x" * 500), HISTORY, "And in London?") == ("And in London?")


def test_long_earlier_messages_are_clipped() -> None:
    model = Rewriter("q")

    standalone_question(model, [Message("assistant", "word " * 1000)], "Why?")

    line = model.calls[0][1][0].content.splitlines()[1]
    assert len(line) <= len("Atlas: ") + 1000
    assert line.endswith("…")
