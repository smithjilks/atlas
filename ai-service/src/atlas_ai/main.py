"""ASGI entry point."""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from starlette.concurrency import run_in_threadpool

from atlas_ai.answering import Answer, Finished, QuestionAnswering, Token
from atlas_ai.auth import Caller, NoWorkspaceError, TokenVerifier, UnauthenticatedError
from atlas_ai.config import Settings, get_settings
from atlas_ai.conversations import ConversationNotFoundError, CoreConversations
from atlas_ai.discovery import ConsulRegistration, outbound_address
from atlas_ai.model_access import AccessDeniedError, CoreModelSettings, NotConfiguredError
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


class QueryResponse(_Camel):
    answer: str
    citations: list[CitationResponse]
    model: str | None
    provider: str | None

    @classmethod
    def of(cls, answer: Answer) -> "QueryResponse":
        return cls(
            answer=answer.text,
            citations=[CitationResponse.model_validate(c.to_json()) for c in answer.citations],
            model=answer.model,
            provider=answer.provider,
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


def create_app(
    settings: Settings | None = None,
    answering: QuestionAnswering | None = None,
    verifier: TokenVerifier | None = None,
) -> FastAPI:
    """Build the app. Collaborators are injected so tests can replace them."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    state: dict = {"answering": answering, "verifier": verifier}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if state["verifier"] is None:
            state["verifier"] = TokenVerifier(settings.jwks_url, settings.auth_issuer)
        if state["answering"] is None:
            state["answering"] = _build_answering(settings)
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
            yield
        finally:
            if registration:
                registration.deregister()

    app = FastAPI(title="Atlas AI service", lifespan=lifespan)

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

    @app.exception_handler(NotConfiguredError)
    async def not_configured(_: Request, error: NotConfiguredError) -> JSONResponse:
        return _problem(409, "ai_not_configured", str(error))

    @app.exception_handler(ConversationNotFoundError)
    async def no_conversation(_: Request, error: ConversationNotFoundError) -> JSONResponse:
        return _problem(404, "conversation_not_found", str(error))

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

    return app


def _build_answering(settings: Settings) -> QuestionAnswering:
    from qdrant_client import QdrantClient

    from atlas_ai.retrieval import build_retriever

    graph = None
    if settings.graph and settings.neo4j_url:
        from neo4j import GraphDatabase

        graph = GraphDatabase.driver(
            settings.neo4j_url, auth=(settings.neo4j_user, settings.neo4j_password)
        )
    retriever = build_retriever(settings, QdrantClient(url=settings.qdrant_url), graph)
    return QuestionAnswering(
        CoreModelSettings(settings.core_url, settings.service_token),
        retriever,
        ModelFactory(
            settings.max_answer_tokens,
            settings.model_timeout_seconds,
            settings.allowed_ollama_hosts,
        ),
        CoreConversations(settings.core_url, settings.service_token, settings.history_messages),
    )


def run() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run("atlas_ai.main:app", host="0.0.0.0", port=settings.port, factory=False)


app = create_app()
