import asyncio
from types import SimpleNamespace

from atlas_eval.judge import JUDGE_PROMPT, Judge, Verdict
from atlas_eval.usage import UsageMeter


class Messages:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def parse(self, **kwargs):
        self.calls.append(kwargs)
        verdict = Verdict(reasoning="Matches the reference.", score=5, abstained=False)
        usage = SimpleNamespace(input_tokens=300, output_tokens=40)
        return SimpleNamespace(
            parsed_output=verdict, usage=usage, model=kwargs["model"], stop_reason="end_turn"
        )


def test_the_judge_grades_against_the_reference_and_counts_its_tokens() -> None:
    messages, meter = Messages(), UsageMeter()
    judge = Judge(SimpleNamespace(messages=messages), "claude-sonnet-5-5", meter)

    verdict = asyncio.run(judge.grade("How much leave?", "25 days.", "25 days [1]."))

    assert verdict.score == 5
    (call,) = messages.calls
    assert call["system"] == JUDGE_PROMPT
    assert call["output_format"] is Verdict
    assert "<reference>\n25 days.\n</reference>" in call["messages"][0]["content"]
    assert meter.by_model["claude-sonnet-5-5"].input_tokens == 300
    assert meter.summary()["costUsd"] == round((300 * 3 + 40 * 15) / 1e6, 4)
