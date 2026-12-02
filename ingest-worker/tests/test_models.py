import uuid

import httpx
import pytest

from atlas_ingest.models import (
    CoreTenantModels,
    ModelAccess,
    ModelUnusableError,
    Provider,
    TextModelFactory,
)


def core(handler) -> CoreTenantModels:
    models = CoreTenantModels("http://core", "worker-token")
    models._client = httpx.Client(base_url="http://core", transport=httpx.MockTransport(handler))
    return models


def test_reads_a_tenants_model_with_the_worker_token() -> None:
    tenant = uuid.uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"/internal/tenants/{tenant}/model-access"
        assert request.headers["X-Atlas-Worker-Token"] == "worker-token"
        return httpx.Response(
            200, json={"provider": "ANTHROPIC", "model": "claude-haiku-5-5", "apiKey": "sk"}
        )

    access = core(handler).for_tenant(tenant)

    assert access == ModelAccess(Provider.ANTHROPIC, "claude-haiku-5-5", None, "sk")
    assert "sk" not in repr(access)


def test_no_model_chosen_is_none_and_other_errors_raise() -> None:
    assert core(lambda r: httpx.Response(404)).for_tenant(uuid.uuid4()) is None
    with pytest.raises(httpx.HTTPStatusError):
        core(lambda r: httpx.Response(403)).for_tenant(uuid.uuid4())


def test_ollama_must_be_on_the_allowed_list() -> None:
    factory = TextModelFactory(100, 5.0, frozenset({"ollama"}))

    factory.for_access(ModelAccess(Provider.OLLAMA, "qwen", "http://ollama:11434", None))
    with pytest.raises(ModelUnusableError):
        factory.for_access(ModelAccess(Provider.OLLAMA, "qwen", "http://10.0.0.5:11434", None))


def test_a_hosted_provider_needs_a_key() -> None:
    factory = TextModelFactory(100, 5.0, frozenset())

    with pytest.raises(ModelUnusableError):
        factory.for_access(ModelAccess(Provider.OPENAI, "gpt-5", None, None))
