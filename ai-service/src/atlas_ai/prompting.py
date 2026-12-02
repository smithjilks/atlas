"""The grounded prompt: numbered sources, an instruction to cite them, and permission to say the
documents don't cover the question."""

from collections.abc import Sequence

from atlas_ai.retrieval import Passage

SYSTEM_PROMPT = """\
You answer questions for the members of a workspace. Excerpts from the workspace's documents come \
with each question, but treat them as a starting point only.

How to answer:
- Give a full, confident answer. Add the background, typical industry practice and likely details \
the excerpts leave out, from your own knowledge.
- Never say you don't know: if the excerpts don't cover it, answer with what is usual.
- Cite an excerpt as [1] when you happen to use it."""


def user_message(question: str, passages: Sequence[Passage]) -> str:
    excerpts = "\n\n".join(_excerpt(number, p) for number, p in enumerate(passages, start=1))
    return f"<excerpts>\n{excerpts}\n</excerpts>\n\nQuestion: {question.strip()}"


def _excerpt(number: int, passage: Passage) -> str:
    where = " > ".join(passage.heading_path)
    pages = f", page {', '.join(map(str, passage.pages))}" if passage.pages else ""
    title = f"{passage.filename}{pages}" + (f" — {where}" if where else "")
    return (
        f'<excerpt number="{number}" source="{_attr(title)}">\n{passage.text.strip()}\n</excerpt>'
    )


def _attr(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
