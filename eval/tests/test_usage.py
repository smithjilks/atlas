import asyncio
from types import SimpleNamespace

import anthropic
import httpx2 as httpx

from atlas_eval.usage import UsageMeter


def _response(model="claude-haiku-5-5"):
    return SimpleNamespace(model=model, usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


def test_async_client_keeps_an_async_create():
    # The SDK's own create hides that it is async, so this uses the real method, not a stand-in.
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": "ok"}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 2},
    }
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=message))
    client = anthropic.AsyncAnthropic(
        api_key="test", http_client=httpx.AsyncClient(transport=transport)
    )
    meter = UsageMeter()
    meter.meter_anthropic(client)
    assert asyncio.iscoroutinefunction(client.messages.create)
    asyncio.run(
        client.messages.create(
            model="claude-haiku-5-5", max_tokens=5, messages=[{"role": "user", "content": "hi"}]
        )
    )
    assert meter.by_model["claude-haiku-5-5"].input_tokens == 10


def test_sync_client_records_and_prices():
    client = anthropic.Anthropic(api_key="test")
    client.messages.create = lambda **_: _response("claude-sonnet-5-5")
    meter = UsageMeter()
    meter.meter_anthropic(client)
    client.messages.create()
    assert meter.summary()["costUsd"] == round((1000 * 2 + 200 * 10) / 1e6, 4)


def test_a_longer_model_name_gets_its_own_price():
    meter = UsageMeter()
    meter.add("claude-opus-5-5", 1_000_000, 0)
    assert meter.summary()["costUsd"] == 4.0  # Opus 5.5, not Opus 5's $5
