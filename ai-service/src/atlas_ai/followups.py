"""Follow-up questions ("and for contractors?") only make sense with what came before. Retrieval
sees one question at a time, so the model first rewrites the follow-up into a question that
stands on its own, using the conversation's recent messages."""

import re
from collections.abc import Sequence

from atlas_ai.models import ChatModel, Message

REWRITE_PROMPT = """\
You rewrite a member's follow-up question so it can be understood without the conversation \
before it, for searching the workspace's documents.

- Replace pronouns and references ("it", "that policy", "the second one") with what they refer to.
- Keep the member's wording and language otherwise; don't answer the question or add detail.
- If the question already stands on its own, return it unchanged.
- Reply with the question only, no quotes or preamble."""

_CITATION = re.compile(r"\s*\[\d+\]")
_MAX_MESSAGE_CHARS = 1_000


def standalone_question(model: ChatModel, history: Sequence[Message], question: str) -> str:
    """The question rewritten with its history; unchanged (and no model call) without history."""
    if not history:
        return question
    transcript = "\n".join(
        f"{'Member' if m.role == 'user' else 'Atlas'}: {_clip(m.content)}" for m in history
    )
    completion = model.complete(
        REWRITE_PROMPT,
        [
            Message(
                "user",
                f"<conversation>\n{transcript}\n</conversation>\n\n"
                f"Follow-up question: {question.strip()}",
            )
        ],
    )
    rewritten = completion.text.strip().strip('"').strip()
    # A rewrite that is empty or rambles is worse than the follow-up as asked.
    if not rewritten or len(rewritten) > 4 * len(question) + 200:
        return question
    return rewritten


def _clip(text: str) -> str:
    text = " ".join(_CITATION.sub("", text).split())
    return text if len(text) <= _MAX_MESSAGE_CHARS else text[: _MAX_MESSAGE_CHARS - 1] + "…"
