"""The provider adapters against a stand-in server speaking each API."""

import asyncio
import time

import pytest

from atlas_ai.model_access import ModelAccess, Provider
from atlas_ai.models import (
    AnthropicChatModel,
    Failure,
    Message,
    ModelError,
    ModelFactory,
    OpenAICompatibleChatModel,
    TextDelta,
)
from tests.fake_model import REFUSING_MODEL, REJECTED_KEY, FakeModelServer

PROMPT = (
    '<excerpts>\n<excerpt number="1" source="a.pdf — Leave > Annual">\n'
    "Leave is 25 days. More.\n</excerpt>\n</excerpts>"
)


@pytest.fixture(scope="module")
def server():
    fake = FakeModelServer().start()
    yield fake
    fake.stop()


def test_anthropic_sends_the_system_prompt_and_reads_the_text(server) -> None:
    model = AnthropicChatModel("sk-ant-test", "claude-haiku-5-5", 512, 5, base_url=server.url)

    completion = model.complete("Be grounded.", [Message("user", PROMPT)])

    assert completion.text == "According to the documents: Leave is 25 days. [1]"
    assert (completion.model, completion.input_tokens, completion.output_tokens) == (
        "claude-haiku-5-5",
        100,
        20,
    )
    request = server.requests[-1]
    assert request["path"] == "/v1/messages"
    assert request["body"]["system"] == "Be grounded."
    assert request["body"]["max_tokens"] == 512
    assert "thinking" not in request["body"]
    assert request["key"].removeprefix("Bearer ") == "sk-ant-test"


def test_openai_compatible_puts_the_system_prompt_first(server) -> None:
    model = OpenAICompatibleChatModel(
        "OpenAI", f"{server.url}/v1", "sk-proj-test", "gpt-5", 512, 5, newer_token_limit=True
    )

    completion = model.complete("Be grounded.", [Message("user", PROMPT)])

    assert completion.text.endswith("[1]")
    body = server.requests[-1]["body"]
    assert server.requests[-1]["path"] == "/v1/chat/completions"
    assert body["messages"][0] == {"role": "system", "content": "Be grounded."}
    assert body["max_completion_tokens"] == 512
    assert "max_tokens" not in body


@pytest.mark.parametrize(
    ("key", "model_name", "failure"),
    [(REJECTED_KEY, "gpt-5", Failure.BAD_KEY), ("sk-ok", "missing-model", Failure.UNKNOWN_MODEL)],
)
def test_provider_errors_become_failures_an_admin_can_act_on(
    server, key: str, model_name: str, failure: Failure
) -> None:
    for model in (
        AnthropicChatModel(key, model_name, 512, 5, base_url=server.url),
        OpenAICompatibleChatModel("DeepSeek", f"{server.url}/v1", key, model_name, 512, 5),
    ):
        with pytest.raises(ModelError) as raised:
            model.complete("s", [Message("user", "q")])
        assert raised.value.failure == failure


def test_an_unreachable_provider_is_reported_as_such() -> None:
    model = OpenAICompatibleChatModel("Ollama", "http://127.0.0.1:9/v1", "ollama", "m", 64, 1)

    with pytest.raises(ModelError) as raised:
        model.complete("s", [Message("user", "q")])

    assert raised.value.failure == Failure.UNREACHABLE


def test_ollama_must_be_on_the_allowed_hosts() -> None:
    factory = ModelFactory(512, 5, frozenset({"localhost"}))

    with pytest.raises(ModelError, match="allowed list"):
        factory.for_workspace(ModelAccess(Provider.OLLAMA, "qwen3", "http://169.254.169.254", None))

    model = factory.for_workspace(
        ModelAccess(Provider.OLLAMA, "qwen3", "http://localhost:11434", None)
    )
    assert isinstance(model, OpenAICompatibleChatModel)


def test_hosted_providers_need_a_key() -> None:
    factory = ModelFactory(512, 5, frozenset())

    with pytest.raises(ModelError) as raised:
        factory.for_workspace(ModelAccess(Provider.DEEPSEEK, "deepseek-chat", None, None))

    assert raised.value.failure == Failure.BAD_KEY


async def _collect(stream):
    pieces, final = [], None
    async for event in stream:
        if isinstance(event, TextDelta):
            pieces.append(event.text)
        else:
            final = event
    return pieces, final


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_streaming_yields_the_answer_in_pieces_then_the_whole_completion(server, provider) -> None:
    model = _model(server, provider, "stand-in")

    pieces, final = asyncio.run(_collect(model.stream("Be grounded.", [Message("user", PROMPT)])))

    assert len(pieces) > 3
    assert "".join(pieces) == "According to the documents: Leave is 25 days. [1]"
    assert final.text == "".join(pieces)
    assert (final.model, final.input_tokens, final.output_tokens) == ("stand-in", 100, 20)
    assert server.requests[-1]["body"]["stream"] is True


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_a_rejected_key_fails_the_stream_before_any_text(server, provider) -> None:
    model = _model(server, provider, "stand-in", key=REJECTED_KEY)

    with pytest.raises(ModelError) as error:
        asyncio.run(_collect(model.stream("s", [Message("user", PROMPT)])))

    assert error.value.failure is Failure.BAD_KEY


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_a_refusal_ends_the_stream_with_an_error(server, provider) -> None:
    model = _model(server, provider, REFUSING_MODEL)

    with pytest.raises(ModelError) as error:
        asyncio.run(_collect(model.stream("s", [Message("user", PROMPT)])))

    assert error.value.failure is Failure.REFUSED


def test_closing_the_stream_early_closes_the_providers_connection() -> None:
    slow = FakeModelServer(token_delay=0.05).start()
    try:
        model = _model(slow, "openai", "stand-in")

        async def first_piece_then_stop() -> None:
            stream = model.stream("s", [Message("user", PROMPT)])
            async for _ in stream:
                break
            await stream.aclose()

        asyncio.run(first_piece_then_stop())
        time.sleep(0.5)

        assert slow.requests[-1].get("closed_early") is True
    finally:
        slow.stop()


def _model(server, provider: str, model: str, key: str = "sk-test"):
    if provider == "anthropic":
        return AnthropicChatModel(key, model, 512, 5, base_url=server.url)
    return OpenAICompatibleChatModel("OpenAI", f"{server.url}/v1", key, model, 512, 5)
