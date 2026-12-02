"""Drafting candidate questions from the corpus with a model, one section at a time.

The model must quote the sentence that answers each question; candidates whose quote isn't in
the document, or whose question repeats one already drafted, are dropped. Everything drafted
here is only a candidate until someone accepts it with the review script.
"""

import logging
import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

from atlas_eval import corpus, golden

logger = logging.getLogger(__name__)

GENERATE_PROMPT = """\
You write test questions for a company's document assistant. Employees ask it questions in their \
own words; it answers from the company's documents.

From the section below, write {n} questions an employee might really ask, each with:
- the answer, in one or two plain sentences, using only the section;
- a quote: a short passage copied word for word from the section that contains the answer;
- a kind: "fact" for a single stated fact, "table" when the answer comes from a table, \
"reasoning" when it needs two facts combined or a small calculation (say how in the answer).

Make the questions varied: ask the way people talk ("Can I...", "What happens if..."), not by \
repeating the section's wording, and don't ask about the section's heading or purpose. Skip \
anything trivial."""


class _Draft(BaseModel):
    question: str
    answer: str
    quote: str
    kind: Literal["fact", "table", "reasoning"]


class _Drafts(BaseModel):
    questions: list[_Draft] = Field(max_length=6)


def generate(
    client,
    model: str,
    sources: Sequence[corpus.Source],
    existing: Sequence[golden.Pair],
    per_section: int = 2,
) -> list[golden.Pair]:
    """New candidates for the sources (client: anthropic.Anthropic)."""
    seen = {golden.normalise(p.question) for p in existing}
    numbers = [int(m.group(1)) for p in existing if (m := re.search(r"-(\d+)$", p.id))]
    next_number = max(numbers, default=0) + 1
    drafted: list[golden.Pair] = []
    for source in sources:
        text = golden.normalise(corpus.plain_text(source))
        for heading, body in corpus.sections(source):
            response = client.messages.parse(
                model=model,
                max_tokens=2048,
                system=GENERATE_PROMPT.format(n=per_section),
                messages=[
                    {
                        "role": "user",
                        "content": f"<document>{source.title}</document>\n"
                        f"<section>{heading}\n\n{body}\n</section>",
                    }
                ],
                output_format=_Drafts,
            )
            for draft in (response.parsed_output or _Drafts(questions=[])).questions:
                key = golden.normalise(draft.question)
                if key in seen:
                    continue
                if golden.normalise(draft.quote) not in text:
                    logger.info("Dropped (quote not in %s): %s", source.filename, draft.question)
                    continue
                seen.add(key)
                drafted.append(
                    golden.Pair(
                        id=f"{source.slug}-{next_number:03d}",
                        question=draft.question,
                        reference=draft.answer,
                        kind=draft.kind,
                        source=source.filename,
                        quote=draft.quote,
                        origin=f"generated:{model}",
                    )
                )
                next_number += 1
    return drafted
