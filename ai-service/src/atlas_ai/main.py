"""ASGI entry point."""

import itertools
import json
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from starlette.concurrency import run_in_threadpool

from atlas_ai import telemetry
from atlas_ai.agent import mcp_server
from atlas_ai.agent.runs import (
    Activity,
    AgentRuns,
    Answered,
    ApprovalNeeded,
    RunNotFoundError,
    RunNotWaitingError,
    Started,
)
from atlas_ai.answering import Answer, Finished, QuestionAnswering, Token
from atlas_ai.auth import Caller, NoWorkspaceError, TokenVerifier, UnauthenticatedError
from atlas_ai.config import Settings, get_settings
from atlas_ai.conversations import ConversationNotFoundError, CoreConversations
from atlas_ai.discovery import ConsulRegistration, outbound_address
from atlas_ai.guard import GuardBlockedError
from atlas_ai.guard.grounding import Grounding
from atlas_ai.model_access import AccessDeniedError, CoreModelSettings, NotConfiguredError
from atlas_ai.model_routing import ModelRouter
from atlas_ai.models import Failure, ModelError, ModelFactory

logger = logging.getLogger(__name__)

MAX_QUESTION_LENGTH = 2000


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class QueryRequest(_Camel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


class StreamRequest(QueryRequest):
    conversation_id: UUID | None = None


class CitationResponse(_Camel):
    number: int
    document_id: str
    filename: str
    heading_path: list[str]
    pages: list[int]
    snippet: str


class GroundingResponse(_Camel):
    checked: int
    supported: int
    unsupported: list[str]
    contradicted: list[str]


class QueryResponse(_Camel):
    answer: str
    citations: list[CitationResponse]
    model: str | None
    provider: str | None
    # Which cited sentences their sources support; null when the check didn't run.
    grounding: GroundingResponse | None = None

    @classmethod
    def of(cls, answer: Answer) -> "QueryResponse":
        return cls(
            answer=answer.text,
            citations=[CitationResponse.model_validate(c.to_json()) for c in answer.citations],
            model=answer.model,
            provider=answer.provider,
            grounding=answer.grounding.to_json() if answer.grounding else None,
        )


def _problem_body(status: int, code: str, detail: str) -> dict:
    return {"type": f"urn:atlas:problem:{code}", "title": code, "status": status, "detail": detail}


def _problem(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        _problem_body(status, code, detail),
        status_code=status,
        media_type="application/problem+json",
    )


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def _server_sent_events(events: AsyncIterator[Token | Finished]) -> AsyncIterator[str]:
    """token events while the answer is written, then one citations event, always last. A model
    failure part-way becomes an error event (the status line has already gone out)."""
    try:
        async for event in events:
            if isinstance(event, Token):
                yield _event("token", {"text": event.text})
            else:
                yield _event(
                    "citations",
                    {
                        "answer": event.answer.text,
                        "citations": [c.to_json() for c in event.answer.citations],
                        "model": event.answer.model,
                        "provider": event.answer.provider,
                        "grounding": _grounding(event.answer.grounding),
                        "conversationId": event.conversation_id,
                        "messageId": event.message_id,
                    },
                )
    except ModelError as error:
        logger.warning("Model failed mid-answer: %s (%s)", error, error.failure.value)
        status = _FAILURE_STATUS[error.failure]
        yield _event("error", _problem_body(status, error.failure.value, str(error)))
    except Exception:
        logger.exception("Answer stream failed")
        yield _event("error", _problem_body(502, "model_failed", "The answer couldn't be finished"))


# A key, model or rate-limit problem is the workspace's to fix (409); an outage is upstream (502).
_FAILURE_STATUS = {
    Failure.BAD_KEY: 409,
    Failure.UNKNOWN_MODEL: 409,
    Failure.RATE_LIMITED: 429,
    Failure.UNREACHABLE: 502,
    Failure.REFUSED: 422,
    Failure.FAILED: 502,
}


class RunRequest(_Camel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


class DecisionRequest(_Camel):
    approved: bool


def _run_events(events) -> Iterator[str]:
    """The run as server-sent events: `run` (its id) first, `activity` for each tool call,
    then either `approval` (the run is paused for the member) or `answer`. A failure after the
    stream has started becomes an `error` event."""
    try:
        for event in events:
            match event:
                case Started(run_id):
                    yield _event("run", {"runId": run_id})
                case Activity(entry):
                    yield _event("activity", _activity_json(entry))
                case ApprovalNeeded(entry):
                    yield _event("approval", _activity_json(entry))
                case Answered():
                    yield _event("answer", _answer_json(event))
    except NotConfiguredError as error:
        yield _event("error", _problem_body(409, "ai_not_configured", str(error)))
    except GuardBlockedError as error:
        yield _event("error", _problem_body(422, "blocked_by_guard", str(error)))
    except AccessDeniedError as error:
        yield _event("error", _problem_body(403, "forbidden", str(error)))
    except ModelError as error:
        logger.warning("Model failed in an assistant run: %s (%s)", error, error.failure.value)
        status = _FAILURE_STATUS[error.failure]
        yield _event("error", _problem_body(status, error.failure.value, str(error)))
    except Exception:
        logger.exception("Assistant run failed")
        yield _event("error", _problem_body(502, "agent_failed", "The assistant couldn't finish"))


def _activity_json(entry: dict) -> dict:
    return {
        "callId": entry["call_id"],
        "tool": entry["tool"],
        "arguments": entry["arguments"],
        "status": entry.get("status", "waiting"),
        "summary": entry.get("summary", ""),
    }


def _answer_json(answer: Answered) -> dict:
    return {
        "answer": answer.text,
        "citations": [c.to_json() for c in answer.citations],
        "stopped": answer.stopped,
        "steps": answer.steps,
        "tokens": answer.tokens,
        "grounding": _grounding(answer.grounding),
    }


def _grounding(grounding: Grounding | None) -> dict | None:
    return grounding.to_json() if grounding else None


def create_app(
    settings: Settings | None = None,
    answering: QuestionAnswering | None = None,
    verifier: TokenVerifier | None = None,
    assistant: "Assistant | None" = None,
) -> FastAPI:
    """Build the app. Collaborators are injected so tests can replace them."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    state: dict = {"answering": answering, "verifier": verifier, "assistant": assistant}
    tracing = (
        telemetry.configure(
            settings.service_name,
            settings.environment,
            settings.otlp_traces_endpoint,
            settings.langfuse,
        )
        if settings.tracing_enabled
        else None
    )
    mcp = mcp_server.build(
        lambda: state["verifier"],
        lambda: assistant_for().toolbox,
        lambda who: assistant_for().search_key(who),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if state["verifier"] is None:
            state["verifier"] = TokenVerifier(settings.jwks_url, settings.auth_issuer)
        if state["answering"] is None:
            state["answering"] = _build_answering(settings)
        if state["assistant"] is None and settings.agent:
            state["assistant"] = _build_assistant(
                settings,
                state["answering"].retriever,
                state["answering"].guard,
                state["answering"].usage,
                state["answering"].prices,
            )
        registration = None
        if settings.consul_enabled:
            registration = ConsulRegistration(
                f"http://{settings.consul_host}:{settings.consul_port}",
                settings.service_name,
                settings.advertise_host or outbound_address(),
                settings.port,
                settings.instance_id,
            )
            registration.register()
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            if registration:
                registration.deregister()
            if state["assistant"] is not None:
                state["assistant"].close()
            if tracing is not None:
                tracing.shutdown()

    app = FastAPI(
        title="Atlas AI service",
        lifespan=lifespan,
        # A server span per request; not for health checks (Consul and probes poll them), and
        # without FastAPI's spans for each dependency and serialisation step.
        telemetry={
            "exclude": lambda scope: scope.get("path") == "/health",
            "operation_spans": False,
        },
    )

    def caller(authorization: Annotated[str | None, Header()] = None) -> Caller:
        return state["verifier"].verify(authorization)

    @app.exception_handler(UnauthenticatedError)
    async def unauthenticated(_: Request, error: UnauthenticatedError) -> JSONResponse:
        return _problem(401, "unauthenticated", str(error))

    @app.exception_handler(NoWorkspaceError)
    async def no_workspace(_: Request, error: NoWorkspaceError) -> JSONResponse:
        return _problem(403, "no_workspace", str(error))

    @app.exception_handler(AccessDeniedError)
    async def denied(_: Request, error: AccessDeniedError) -> JSONResponse:
        return _problem(403, "forbidden", str(error))

    @app.exception_handler(GuardBlockedError)
    async def blocked(_: Request, error: GuardBlockedError) -> JSONResponse:
        return _problem(422, "blocked_by_guard", str(error))

    @app.exception_handler(NotConfiguredError)
    async def not_configured(_: Request, error: NotConfiguredError) -> JSONResponse:
        return _problem(409, "ai_not_configured", str(error))

    @app.exception_handler(ConversationNotFoundError)
    async def no_conversation(_: Request, error: ConversationNotFoundError) -> JSONResponse:
        return _problem(404, "conversation_not_found", str(error))

    @app.exception_handler(RunNotFoundError)
    async def no_run(_: Request, error: RunNotFoundError) -> JSONResponse:
        return _problem(404, "run_not_found", str(error))

    @app.exception_handler(RunNotWaitingError)
    async def not_waiting(_: Request, error: RunNotWaitingError) -> JSONResponse:
        return _problem(409, "run_not_waiting", str(error))

    @app.exception_handler(ModelError)
    async def model_error(_: Request, error: ModelError) -> JSONResponse:
        logger.warning("Model call failed: %s (%s)", error, error.failure.value)
        return _problem(_FAILURE_STATUS[error.failure], error.failure.value, str(error))

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "UP", "service": settings.service_name}

    @app.post(
        "/api/query", tags=["query"], response_model=QueryResponse, response_model_by_alias=True
    )
    def query(request: QueryRequest, who: Annotated[Caller, Depends(caller)]) -> QueryResponse:
        """Answers from the workspace's documents, citing the excerpts it used as [n]."""
        return QueryResponse.of(state["answering"].answer(who, request.question))

    @app.post("/api/query/stream", tags=["query"], response_class=StreamingResponse)
    async def query_stream(
        request: StreamRequest, who: Annotated[Caller, Depends(caller)]
    ) -> StreamingResponse:
        """Like /api/query, streamed as server-sent events: `token` events with the answer's text,
        then one `citations` event with the cited answer and the saved conversation. Pass
        `conversationId` to ask a follow-up; the turn is added to that conversation."""
        answering: QuestionAnswering = state["answering"]
        conversation_id = str(request.conversation_id) if request.conversation_id else None
        prepared = await run_in_threadpool(
            answering.prepare, who, request.question, conversation_id
        )
        return StreamingResponse(
            _server_sent_events(answering.stream(prepared)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def assistant_for() -> "Assistant":
        if state["assistant"] is None:
            raise AssistantOffError()
        return state["assistant"]

    @app.exception_handler(AssistantOffError)
    async def assistant_off(_: Request, error: AssistantOffError) -> JSONResponse:
        return _problem(503, "assistant_off", "The assistant isn't enabled on this server")

    def _stream(events) -> StreamingResponse:
        return StreamingResponse(
            _run_events(events),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/agent/runs", tags=["assistant"], response_class=StreamingResponse)
    def start_run(request: RunRequest, who: Annotated[Caller, Depends(caller)]):
        """Runs the assistant on a question, streamed as server-sent events (see _run_events). A
        run that wants to change something (create a ticket) pauses with an `approval` event."""
        return _stream(assistant_for().runs.start(who, request.question))

    @app.post(
        "/api/agent/runs/{run_id}/decision", tags=["assistant"], response_class=StreamingResponse
    )
    def decide(run_id: UUID, request: DecisionRequest, who: Annotated[Caller, Depends(caller)]):
        """Approves or declines the call a paused run is waiting on, and carries the run on.
        Only the member who started the run can decide."""
        runs = assistant_for().runs
        events = runs.resume(who, run_id, request.approved)
        first = next(events)  # ownership and waiting are checked before the stream starts
        return _stream(itertools.chain([first], events))

    @app.get("/api/agent/runs/{run_id}", tags=["assistant"])
    def view_run(run_id: UUID, who: Annotated[Caller, Depends(caller)]) -> dict:
        view = assistant_for().runs.view(who, run_id)
        return {
            "runId": view.run_id,
            "question": view.question,
            "activity": [_activity_json(e) for e in view.activity],
            "waiting": _activity_json(view.waiting) if view.waiting else None,
            "answer": _answer_json(view.answer) if view.answer else None,
        }

    @app.get("/api/agent/sample-data", tags=["assistant"])
    def sample_data(who: Annotated[Caller, Depends(caller)]) -> dict:
        """Whether the workspace has company data for the assistant's SQL tool."""
        return {"loaded": assistant_for().has_sample_data(who.tenant_id)}

    @app.post("/api/agent/sample-data", tags=["assistant"])
    def load_sample_data(who: Annotated[Caller, Depends(caller)]) -> dict:
        """Loads (or reloads) the sample company data into the workspace. Admins only."""
        assistant = assistant_for()
        assistant.permissions.require(who.token, "SETTINGS_MANAGE")
        return {"loaded": True, "rows": assistant.load_sample_data(who.tenant_id)}

    @app.get("/api/agent/tickets", tags=["assistant"])
    def tickets(who: Annotated[Caller, Depends(caller)]) -> list[dict]:
        """The workspace's tickets in the mock Jira, newest first."""
        return [
            {
                "key": t.key,
                "summary": t.summary,
                "description": t.description,
                "priority": t.priority,
                "createdAt": t.created_at.isoformat(),
            }
            for t in assistant_for().jira.list(who.tenant_id)
        ]

    app.mount("/api/agent/mcp", mcp_server.http_app(mcp))
    return app


class AssistantOffError(Exception):
    """The server runs without the assistant (agent=false)."""


class Assistant:
    """The assistant's parts: its runs, the mock Jira, sample data, and the connections they use."""

    def __init__(
        self, settings: Settings, retriever, pool, checkpointer, guard=None, usage=None, prices=None
    ) -> None:
        from atlas_ai.agent.documents import DocumentSearchTool
        from atlas_ai.agent.graph import Limits
        from atlas_ai.agent.jira import CreateTicketTool, MockJira
        from atlas_ai.agent.sql import SqlTool
        from atlas_ai.agent.tools import Toolbox
        from atlas_ai.agent.web import WebSearchTool
        from atlas_ai.permissions import CorePermissions

        self._settings = settings
        self._pool = pool
        self.jira = MockJira(settings.agent_conninfo)
        self.permissions = CorePermissions(settings.core_url, settings.service_token)
        self._model_settings = CoreModelSettings(settings.core_url, settings.service_token)
        self.toolbox = Toolbox(
            [
                DocumentSearchTool(retriever, guard),
                SqlTool(settings.reader_conninfo, settings.agent_max_rows),
                WebSearchTool(settings.tavily_api_key, guard=guard),
                CreateTicketTool(self.jira),
            ]
        )
        self.runs = AgentRuns(
            self._model_settings,
            ModelFactory(
                settings.max_answer_tokens,
                settings.model_timeout_seconds,
                settings.allowed_ollama_hosts,
            ),
            self.toolbox,
            checkpointer,
            Limits(settings.agent_max_steps, settings.agent_token_budget),
            guard,
            usage,
            prices,
        )

    def search_key(self, who: Caller) -> str | None:
        """The workspace's own web search key, if it set one (and chose a model)."""
        try:
            return self._model_settings.for_caller(who.token).search_api_key
        except NotConfiguredError:
            return None

    def has_sample_data(self, tenant_id: UUID) -> bool:
        from atlas_ai.agent import company

        return company.has_data(self._settings.agent_conninfo, tenant_id)

    def load_sample_data(self, tenant_id: UUID) -> dict[str, int]:
        from atlas_ai.agent import company

        return company.load(self._settings.agent_conninfo, tenant_id)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()


def _build_assistant(
    settings: Settings, retriever, guard=None, usage=None, prices=None
) -> Assistant:
    """Migrates the assistant's schemas and opens the checkpointer's connection pool."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from atlas_ai.agent import store

    store.migrate(
        settings.postgres_host,
        settings.postgres_port,
        settings.postgres_db,
        settings.agent_db_user,
        settings.agent_db_password,
    )
    pool = ConnectionPool(
        settings.agent_conninfo,
        min_size=1,
        max_size=8,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )
    checkpointer = PostgresSaver(pool)
    checkpointer.setup()
    return Assistant(settings, retriever, pool, checkpointer, guard, usage, prices)


def _build_answering(settings: Settings) -> QuestionAnswering:
    from qdrant_client import QdrantClient

    from atlas_ai.retrieval import build_retriever

    graph = None
    if settings.graph and settings.neo4j_url:
        from neo4j import GraphDatabase

        graph = GraphDatabase.driver(
            settings.neo4j_url, auth=(settings.neo4j_user, settings.neo4j_password)
        )
    from atlas_ai.pricing import Prices
    from atlas_ai.retrieval import QueryEmbedder
    from atlas_ai.usage import CoreUsageLog

    embedder = QueryEmbedder(settings.embedding_model)
    retriever = build_retriever(settings, QdrantClient(url=settings.qdrant_url), graph, embedder)
    cache = None
    if settings.answer_cache:
        import redis

        from atlas_ai.cache import RedisAnswerCache

        cache = RedisAnswerCache(
            redis.Redis(host=settings.redis_host, port=settings.redis_port, socket_timeout=1.0),
            embedder,
            settings.answer_cache_threshold,
            settings.answer_cache_ttl_seconds,
        )
    guard = None
    if settings.guard:
        from atlas_ai.guard.audit import CoreGuardAudit
        from atlas_ai.guard.factory import build_guard

        guard = build_guard(settings, CoreGuardAudit(settings.core_url, settings.service_token))
    return QuestionAnswering(
        CoreModelSettings(settings.core_url, settings.service_token),
        retriever,
        ModelFactory(
            settings.max_answer_tokens,
            settings.model_timeout_seconds,
            settings.allowed_ollama_hosts,
        ),
        CoreConversations(settings.core_url, settings.service_token, settings.history_messages),
        guard,
        ModelRouter() if settings.model_router else None,
        cache,
        CoreUsageLog(settings.core_url, settings.service_token),
        Prices.from_setting(settings.model_prices),
    )


def run() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run("atlas_ai.main:app", host="0.0.0.0", port=settings.port, factory=False)


app = create_app()
