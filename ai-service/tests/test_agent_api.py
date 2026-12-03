"""The assistant's HTTP contract: runs streamed as server-sent events, approvals, and who may do
what. The run logic itself is covered in test_agent.py; here the parts are stand-ins."""

import json
from uuid import uuid4

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from atlas_ai.agent.jira import CreateTicketTool
from atlas_ai.agent.runs import AgentRuns
from atlas_ai.agent.tools import Toolbox
from atlas_ai.answering import QuestionAnswering
from atlas_ai.auth import Caller, UnauthenticatedError
from atlas_ai.config import Settings
from atlas_ai.main import create_app
from atlas_ai.model_access import AccessDeniedError, NotConfiguredError
from tests.test_agent import Factory, RecordingJira, ScriptedModel, answer, call
from tests.test_agent import Settings as ModelSettings

TENANT = uuid4()
MEMBERS = {"admin": Caller(uuid4(), TENANT, "admin"), "member": Caller(uuid4(), TENANT, "member")}


class Verifier:
    def verify(self, authorization: str | None) -> Caller:
        token = (authorization or "").removeprefix("Bearer ")
        if token not in MEMBERS:
            raise UnauthenticatedError("Sign in first")
        return MEMBERS[token]


class Permissions:
    def require(self, token: str, permission: str) -> None:
        if token != "admin":
            raise AccessDeniedError("Only workspace admins can do that")


class Assistant:
    def __init__(self, model: ScriptedModel, settings=None) -> None:
        self.jira = RecordingJira()
        self.jira.list = lambda tenant_id: []
        self.permissions = Permissions()
        self.loaded: list = []
        self.toolbox = Toolbox([CreateTicketTool(self.jira)])
        self.runs = AgentRuns(
            settings or ModelSettings(), Factory(model), self.toolbox, InMemorySaver()
        )

    def search_key(self, who) -> str | None:
        return None

    def has_sample_data(self, tenant_id) -> bool:
        return tenant_id in self.loaded

    def load_sample_data(self, tenant_id) -> dict[str, int]:
        self.loaded.append(tenant_id)
        return {"people": 12}

    def close(self) -> None:
        pass


def client(assistant: Assistant) -> TestClient:
    app = create_app(
        Settings(consul_enabled=False),
        QuestionAnswering(None, None, None),  # type: ignore[arg-type]
        Verifier(),  # type: ignore[arg-type]
        assistant,  # type: ignore[arg-type]
    )
    return TestClient(app)


def events(response) -> list[tuple[str, dict]]:
    parsed, name = [], None
    for line in response.text.splitlines():
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            parsed.append((name, json.loads(line.removeprefix("data: "))))
    return parsed


def post(test_client: TestClient, path: str, body: dict, token: str = "member"):
    return test_client.post(path, json=body, headers={"Authorization": f"Bearer {token}"})


def test_a_run_streams_its_id_activity_and_answer() -> None:
    model = ScriptedModel([answer("Hello.")])

    response = post(client(Assistant(model)), "/api/agent/runs", {"question": "Hi"})

    assert response.headers["content-type"].startswith("text/event-stream")
    names = [name for name, _ in events(response)]
    assert names == ["run", "answer"]
    assert events(response)[1][1]["answer"] == "Hello."


def test_a_ticket_waits_for_approval_and_is_created_once_approved() -> None:
    assistant = Assistant(
        ScriptedModel(
            [
                call("create_jira_ticket", summary="Fix it", description="d", priority="High"),
                answer("Created OPS-1."),
            ]
        )
    )
    test_client = client(assistant)

    started = events(post(test_client, "/api/agent/runs", {"question": "Open a ticket"}))

    assert [n for n, _ in started] == ["run", "approval"]
    waiting = started[1][1]
    assert waiting["tool"] == "create_jira_ticket"
    assert waiting["arguments"]["summary"] == "Fix it"
    assert assistant.jira.created == []
    run_id = started[0][1]["runId"]
    view = test_client.get(f"/api/agent/runs/{run_id}", headers={"Authorization": "Bearer member"})
    assert view.json()["waiting"]["tool"] == "create_jira_ticket"

    decided = events(post(test_client, f"/api/agent/runs/{run_id}/decision", {"approved": True}))

    assert [n for n, _ in decided] == ["activity", "answer"]
    assert decided[0][1]["status"] == "done"
    assert len(assistant.jira.created) == 1


def test_another_member_cannot_decide_or_see_a_run() -> None:
    assistant = Assistant(
        ScriptedModel([call("create_jira_ticket", summary="s", description="d", priority="Low")])
    )
    test_client = client(assistant)
    run_id = events(post(test_client, "/api/agent/runs", {"question": "Ticket"}))[0][1]["runId"]

    decided = post(
        test_client, f"/api/agent/runs/{run_id}/decision", {"approved": True}, token="admin"
    )
    viewed = test_client.get(f"/api/agent/runs/{run_id}", headers={"Authorization": "Bearer admin"})

    assert decided.status_code == 404
    assert viewed.status_code == 404
    assert assistant.jira.created == []


def test_deciding_on_a_finished_run_is_a_conflict() -> None:
    test_client = client(Assistant(ScriptedModel([answer("Hi.")])))
    run_id = events(post(test_client, "/api/agent/runs", {"question": "Hi"}))[0][1]["runId"]

    response = post(test_client, f"/api/agent/runs/{run_id}/decision", {"approved": True})

    assert response.status_code == 409
    assert response.json()["title"] == "run_not_waiting"


def test_a_workspace_without_a_model_gets_an_error_event() -> None:
    class Unconfigured:
        def for_caller(self, token):
            raise NotConfiguredError("This workspace hasn't chosen an AI model yet")

    test_client = client(Assistant(ScriptedModel([]), Unconfigured()))

    streamed = events(post(test_client, "/api/agent/runs", {"question": "Hi"}))

    assert streamed[-1][0] == "error"
    assert streamed[-1][1]["title"] == "ai_not_configured"


def test_only_admins_load_the_sample_data() -> None:
    assistant = Assistant(ScriptedModel([]))
    test_client = client(assistant)

    refused = post(test_client, "/api/agent/sample-data", {}, token="member")
    loaded = post(test_client, "/api/agent/sample-data", {}, token="admin")
    status = test_client.get("/api/agent/sample-data", headers={"Authorization": "Bearer member"})

    assert refused.status_code == 403
    assert loaded.json() == {"loaded": True, "rows": {"people": 12}}
    assert status.json() == {"loaded": True}


def test_signing_in_is_required() -> None:
    response = post(
        client(Assistant(ScriptedModel([]))), "/api/agent/runs", {"question": "Hi"}, "x"
    )

    assert response.status_code == 401
