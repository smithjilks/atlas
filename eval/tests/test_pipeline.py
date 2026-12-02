"""The whole answering pipeline on the real corpus index, with the stand-in model answering."""

from tests.fake_model import FakeModelServer

from atlas_ai.model_access import Provider
from atlas_eval.golden import Pair
from atlas_eval.runner import RunConfig, answer_all
from atlas_eval.usage import UsageMeter


def test_questions_are_answered_from_the_indexed_corpus_with_citations() -> None:
    fake = FakeModelServer().start()
    try:
        pairs = [
            Pair(
                "l-1",
                "How many days of annual leave do full-time employees get?",
                "25 days",
                "fact",
                "annual-leave-policy.pdf",
                "25 days",
            ),
            Pair(
                "t-1",
                "What is the hotel limit per night in Paris?",
                "250 euros",
                "table",
                "travel-and-expenses-policy.pdf",
                "250 euros",
            ),
        ]
        config = RunConfig("unused", "stand-in", Provider.OLLAMA, fake.url, concurrency=2)
        meter = UsageMeter()
        results = answer_all(pairs, config, meter)
    finally:
        fake.stop()

    for pair, result in zip(pairs, results, strict=True):
        assert result.error is None
        assert result.retrieved[0] == pair.source, "the expected document ranks first"
        assert result.answer.startswith("According to the documents")
        assert result.citations == 1
    assert meter.by_model["stand-in"].calls == 2
