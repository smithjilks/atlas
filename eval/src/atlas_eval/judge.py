"""An LLM judge that grades an answer against the reference answer with a fixed rubric.

Known biases of LLM judges, and what this one does about them:

- Self-preference: a model rates its own writing higher. The judge is a different model from the
  one answering (by default Sonnet judges Haiku's answers), and isn't told which model answered.
- Verbosity: longer answers get higher scores. The rubric says length earns nothing, and a correct
  short answer gets full marks.
- Position: the order of answers sways pairwise comparisons. Each answer is graded on its own
  against the reference, never side by side.
- Leniency and drift: scores creep without anchors. Every score has a written anchor, the judge
  writes its reasoning before the score, and the prompt is fixed in code, so a change to it shows
  up in review.
"""

from typing import Literal

from pydantic import BaseModel, Field

JUDGE_PROMPT = """\
You grade answers from a company's document assistant. You get the question, a reference answer \
written by a person who checked the documents, and the assistant's answer. Citations like [1] \
point to excerpts you can't see; ignore them.

Grade correctness against the reference answer, on this scale:
5 - Fully correct: every fact the reference needs is there and nothing contradicts it.
4 - Correct, with a small omission or imprecision that wouldn't mislead the reader.
3 - Partly correct: the main point is right but something important is missing or vague.
2 - Mostly wrong or misleading, though some part is right.
1 - Wrong, contradicts the reference, or doesn't answer.

If the reference says the documents don't answer the question, a 5 is an answer that says it \
doesn't know (and may mention related things the documents do cover); any made-up specific \
answer is a 1.
If the reference gives an answer but the assistant says it doesn't know, that is a 1.

Length earns nothing: a short correct answer gets a 5, and extra text that's accurate but not \
asked for neither adds nor subtracts. Extra statements that contradict the reference count as \
errors. Write your reasoning first, briefly, then the score."""


class Verdict(BaseModel):
    reasoning: str = Field(
        description="One to three sentences comparing the answer to the reference."
    )
    score: Literal[1, 2, 3, 4, 5]
    abstained: bool = Field(description="True if the assistant said it doesn't know.")


def judge_message(question: str, reference: str, answer: str) -> str:
    return (
        f"<question>\n{question}\n</question>\n\n<reference>\n{reference}\n</reference>\n\n"
        f"<answer>\n{answer}\n</answer>"
    )


class Judge:
    def __init__(self, client, model: str, meter=None) -> None:
        self._client = client  # anthropic.AsyncAnthropic
        self.model = model
        self._meter = meter

    async def grade(self, question: str, reference: str, answer: str) -> Verdict:
        response = await self._client.messages.parse(
            model=self.model,
            max_tokens=1024,
            system=JUDGE_PROMPT,
            messages=[{"role": "user", "content": judge_message(question, reference, answer)}],
            output_format=Verdict,
        )
        if self._meter is not None:
            self._meter.add(
                response.model, response.usage.input_tokens, response.usage.output_tokens
            )
        if response.parsed_output is None:
            raise ValueError(f"The judge gave no verdict (stop reason {response.stop_reason})")
        return response.parsed_output
