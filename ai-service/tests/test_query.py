"""The query pipeline and its HTTP contract, with stand-ins for core, Qdrant and the model."""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from atlas_ai.answering import NOTHING_FOUND, QuestionAnswering
from atlas_ai.auth import Caller, NoWorkspaceError, UnauthenticatedError
from atlas_ai.config import Settings
from atlas_ai.main import create_app
from atlas_ai.model_access import ModelAccess, NotConfiguredError, Provider
from atlas_ai.models import Completion, Failure, ModelError
from atlas_ai.prompting import SYSTEM_PROMPT
from atlas_ai.retrieval import Passage

TENANT = uuid4()
LEAVE = Passage(
    "doc-1", "handbook.pdf", ("Handbook", "Leave"), (3,), "s-1", "Leave is 25 days.", 0.8
)
HOURS = Passage("doc-2", "hours.pdf", ("Hours",), (), "s-2", "Core hours are 10 to 4.", 0.6)


class Verifier:
    def verify(self, authorization: str | None) -> Caller:
        if authorization == "Bearer no-workspace":
            raise NoWorkspaceError("Choose a workspace first")
        if authorization != "Bearer good":
            raise UnauthenticatedError("Sign in to ask questions")
        return Caller(uuid4(), TENANT, "good")


class FakeSettings:
    def __init__(self, access: ModelAccess | None) -> None:
        self.access = access
        self.tokens: list[str] = []

    def for_caller(self, token: str) -> ModelAccess:
        self.tokens.append(token)
        if self.access is None:
            raise NotConfiguredError("This workspace hasn't chosen an AI model yet")
        return self.access


class Retriever:
    def __init__(self, passages: list[Passage]) -> None:
        self.passages = passages
        self.tenants: list[UUID] = []
        self.questions: list[str] = []

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        self.tenants.append(tenant_id)
        self.questions.append(question)
        return self.passages


class Model:
    def __init__(self, reply: str = "", error: ModelError | None = None) -> None:
        self.reply, self.error = reply, error
        self.calls: list[tuple] = []

    def complete(self, system, messages) -> Completion:
        self.calls.append((system, messages))
        if self.error:
            raise self.error
        return Completion(self.reply, "claude-haiku-5-5")


class Factory:
    def __init__(self, model: Model) -> None:
        self.model = model
        self.accesses: list[ModelAccess] = []

    def for_workspace(self, access: ModelAccess) -> Model:
        self.accesses.append(access)
        return self.model


ANTHROPIC = ModelAccess(Provider.ANTHROPIC, "claude-haiku-5-5", None, "sk-ant-x")


def client(
    settings=None, retriever=None, model=None
) -> tuple[TestClient, FakeSettings, Retriever, Factory]:
    settings = settings or FakeSettings(ANTHROPIC)
    retriever = retriever or Retriever([LEAVE, HOURS])
    factory = Factory(model or Model("Everyone gets 25 days [1][5]."))
    app = create_app(
        Settings(consul_enabled=False),
        QuestionAnswering(settings, retriever, factory),
        Verifier(),  # type: ignore[arg-type]
    )
    return TestClient(app), settings, retriever, factory


def ask(test_client: TestClient, question: str = "How much leave?", token: str = "good"):
    return test_client.post(
        "/api/query", json={"question": question}, headers={"Authorization": f"Bearer {token}"}
    )


def test_answers_with_citations_mapped_to_the_sources() -> None:
    test_client, settings, retriever, factory = client()

    with test_client:
        response = ask(test_client)

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Everyone gets 25 days [1].",
        "citations": [
            {
                "number": 1,
                "documentId": "doc-1",
                "filename": "handbook.pdf",
                "headingPath": ["Handbook", "Leave"],
                "pages": [3],
                "snippet": "Leave is 25 days.",
            }
        ],
        "model": "claude-haiku-5-5",
        "provider": "ANTHROPIC",
        "grounding": None,
    }
    assert settings.tokens == ["good"], "core is asked for the caller's own workspace"
    assert retriever.tenants == [TENANT]
    assert factory.accesses == [ANTHROPIC]


def test_the_model_gets_the_grounding_rules_and_numbered_excerpts() -> None:
    model = Model("x")
    test_client, *_ = client(model=model)

    with test_client:
        ask(test_client, "  How much leave?  ")

    ((system, messages),) = model.calls
    assert system == SYSTEM_PROMPT
    (message,) = messages
    assert message.role == "user"
    assert (
        '<excerpt number="1" source="handbook.pdf, page 3 — Handbook &gt; Leave">'
        not in message.content
    )
    assert (
        '<excerpt number="1" source="handbook.pdf, page 3 — Handbook > Leave">' in message.content
    )
    assert '<excerpt number="2" source="hours.pdf — Hours">' in message.content
    assert message.content.endswith("Question: How much leave?")


def test_nothing_found_answers_without_calling_the_model() -> None:
    model = Model("should not be called")
    test_client, *_ = client(retriever=Retriever([]), model=model)

    with test_client:
        response = ask(test_client)

    assert response.json()["answer"] == NOTHING_FOUND
    assert response.json()["citations"] == []
    assert model.calls == []


def test_a_workspace_without_a_model_is_told_to_ask_an_admin() -> None:
    test_client, _, retriever, _ = client(settings=FakeSettings(None))

    with test_client:
        response = ask(test_client)

    assert response.status_code == 409
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["title"] == "ai_not_configured"
    assert retriever.tenants == [], "nothing else runs"


def test_model_failures_carry_a_code_the_ui_can_explain() -> None:
    test_client, *_ = client(
        model=Model(error=ModelError(Failure.BAD_KEY, "Anthropic rejected the workspace's API key"))
    )

    with test_client:
        response = ask(test_client)

    assert response.status_code == 409
    assert response.json()["title"] == "model_key_rejected"
    assert "rejected" in response.json()["detail"]


def test_callers_must_be_signed_in_to_a_workspace() -> None:
    test_client, *_ = client()

    with test_client:
        assert ask(test_client, token="bad").status_code == 401
        assert ask(test_client, token="no-workspace").status_code == 403
        assert test_client.post("/api/query", json={"question": "x"}).status_code == 401


def test_questions_must_be_present_and_reasonably_short() -> None:
    test_client, *_ = client()

    with test_client:
        assert ask(test_client, "").status_code == 422
        assert ask(test_client, "x" * 2001).status_code == 422
