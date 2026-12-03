"""Service configuration, read from environment variables (twelve-factor)."""

from functools import lru_cache
from typing import TYPE_CHECKING

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from atlas_ai.telemetry import LangfuseSettings


def _shared(name: str) -> AliasChoices:
    """A setting other services share, readable bare or with this service's prefix."""
    return AliasChoices(f"ATLAS_AI_{name}", name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_AI_",
        env_file=("../.env", ".env"),
        extra="ignore",
        populate_by_name=True,
    )

    service_name: str = "ai-service"
    environment: str = "local"
    log_level: str = "INFO"
    port: int = Field(8000, validation_alias=AliasChoices("ATLAS_AI_PORT", "AI_SERVICE_PORT"))

    # Core: verifies callers (its published keys) and holds each workspace's model settings.
    core_url: str = Field("http://localhost:8081", validation_alias=_shared("CORE_URL"))
    auth_issuer: str = Field("atlas", validation_alias=_shared("ATLAS_AUTH_ISSUER"))
    service_token: str = Field(
        "dev-only-service-token-change-me", validation_alias=_shared("ATLAS_SERVICE_TOKEN")
    )

    # Retrieval, matching how the ingestion worker indexed the chunks.
    qdrant_url: str = Field("http://localhost:6333", validation_alias=_shared("QDRANT_URL"))
    qdrant_collection: str = "atlas_chunks"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # Hybrid search adds BM25 term weights (sparse_model) to the dense search and fuses the two.
    hybrid: bool = True
    sparse_model: str = "Qdrant/bm25"
    retrieval_limit: int = 6
    # Chunks less similar than this (dense cosine) are left out of the dense search; with hybrid
    # search off, an empty result means "not in the documents".
    min_score: float = 0.35
    # Re-ranking: the search returns rerank_candidates chunks, a cross-encoder scores each against
    # the question (reading at most reranker_max_length tokens of the pair), and the best
    # retrieval_limit are kept. Chunks scoring below min_relevance (0-1) are dropped. An empty
    # reranker_model turns re-ranking off. On the golden set, 20 candidates rank as well as 50 in
    # half the time, and any min_relevance that empties unanswerable questions also drops
    # answerable ones, so the answering model is left to say "I don't know".
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    rerank_candidates: int = 20
    reranker_max_length: int = 512
    # Scoring 20 candidates of mixed length (up to the chunk limit) on 4 CPU threads: 790 ms in
    # one padded batch, 476 ms in batches of 4.
    reranker_batch_size: int = 4
    min_relevance: float = 0.0
    # Hand the model each found chunk's whole section when the worker stored it (sections up to
    # 1000 tokens). On the golden set: the quote in the top passage 89.7% -> 91.5%, for 3% more
    # words in the prompt.
    expand_sections: bool = True

    # The knowledge graph (the ingestion worker builds it). With graph on, questions that name
    # entities and ask how they relate also get up to graph_candidates passages reached through
    # the graph, for the re-ranker to choose from. Entities mentioned in more than
    # graph_max_mentions chunks are hubs ("manager", the company's own name) and aren't followed.
    # Off by default: on the golden set's 30 multi-hop questions, hybrid search and re-ranking
    # already return 98.3% of the passages an answer needs, the graph returns the same, and p95
    # retrieval on them rises from 235 to 402 ms.
    graph: bool = False
    neo4j_url: str = Field("", validation_alias=_shared("NEO4J_URL"))
    neo4j_user: str = Field("neo4j", validation_alias=_shared("NEO4J_USER"))
    neo4j_password: str = Field("", validation_alias=_shared("NEO4J_PASSWORD"))
    graph_candidates: int = 10
    graph_max_mentions: int = 12

    # Generation.
    max_answer_tokens: int = 2048
    # Recent messages used to rewrite a follow-up into a standalone question.
    history_messages: int = 6
    model_timeout_seconds: float = 60.0
    # Hosts a workspace's Ollama address may point at. The AI service calls that address, so an
    # open list would let a workspace admin reach any host on the service's network.
    ollama_allowed_hosts: str = "localhost,127.0.0.1,host.docker.internal,ollama"

    # The assistant: an agent that answers with tools (the workspace's documents, its company
    # data over read-only SQL, web search, and a mock Jira that needs the member's approval).
    # Its saved runs and the sample company data live in Postgres, in schemas of their own.
    agent: bool = True
    postgres_host: str = Field("localhost", validation_alias=_shared("POSTGRES_HOST"))
    postgres_port: int = Field(5432, validation_alias=_shared("POSTGRES_PORT"))
    postgres_db: str = Field("atlas", validation_alias=_shared("POSTGRES_DB"))
    agent_db_user: str = Field("atlas_agent", validation_alias=_shared("POSTGRES_AGENT_USER"))
    agent_db_password: str = Field("", validation_alias=_shared("POSTGRES_AGENT_PASSWORD"))
    agent_reader_user: str = Field(
        "atlas_agent_reader", validation_alias=_shared("POSTGRES_AGENT_READER_USER")
    )
    agent_reader_password: str = Field(
        "", validation_alias=_shared("POSTGRES_AGENT_READER_PASSWORD")
    )
    # A run stops after this many model turns, or once it has used this many tokens.
    agent_max_steps: int = 8
    agent_token_budget: int = 60_000
    agent_max_rows: int = 50
    # Web search (Tavily): a workspace's own key, or else this one; without either, no web tool.
    tavily_api_key: str = Field("", validation_alias=_shared("TAVILY_API_KEY"))

    # Guardrails around Ask and the assistant (see atlas_ai.guard). Models run on CPU and are
    # downloaded on first start, like the re-ranker. An empty model name turns that layer off.
    guard: bool = True
    guard_injection_model: str = "protectai/deberta-v3-base-prompt-injection-v2"
    guard_injection_threshold: float = 0.9
    # Excerpts and web pages are long and full of rules ("passwords must…"), which the classifier
    # reads as instructions more often than questions: it must be surer before withholding one.
    guard_excerpt_injection_threshold: float = 0.999
    guard_nli_model: str = "cross-encoder/nli-deberta-v3-xsmall"
    guard_grounding_threshold: float = 0.5
    guard_pii: bool = True

    # Cost and latency. The semantic answer cache keeps answers in Redis per workspace, settings
    # and corpus version; the threshold is cosine similarity between the questions.
    redis_host: str = Field("localhost", validation_alias=_shared("REDIS_HOST"))
    redis_port: int = Field(6379, validation_alias=_shared("REDIS_PORT"))
    answer_cache: bool = True
    answer_cache_threshold: float = 0.95
    answer_cache_ttl_seconds: int = 24 * 3600
    # Simple questions go to a workspace's fast model, if it set one.
    model_router: bool = True
    # Extra or overriding prices, USD per million tokens: {"model": [input, output]}.
    model_prices: str = ""

    # Service discovery: register with Consul so the gateway can route to lb://ai-service.
    consul_enabled: bool = True
    consul_host: str = Field("localhost", validation_alias=_shared("CONSUL_HOST"))
    consul_port: int = Field(8500, validation_alias=_shared("CONSUL_PORT"))
    # The address other services, and Consul's health check, reach this instance at. Unset, it is
    # this machine's outbound address (like Spring Cloud Consul), since Consul runs in Docker.
    advertise_host: str | None = None
    instance_id: str | None = None

    # Traces (see telemetry.py): off unless enabled; then sent over OTLP/HTTP to the endpoint,
    # and to Langfuse as well when its keys are set.
    tracing_enabled: bool = Field(False, validation_alias=_shared("ATLAS_TRACING_ENABLED"))
    otlp_traces_endpoint: str | None = Field(
        None, validation_alias=_shared("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    )
    langfuse_host: str = Field("", validation_alias=_shared("LANGFUSE_HOST"))
    langfuse_public_key: str = Field("", validation_alias=_shared("LANGFUSE_PUBLIC_KEY"))
    langfuse_secret_key: str = Field("", validation_alias=_shared("LANGFUSE_SECRET_KEY"))

    @property
    def langfuse(self) -> "LangfuseSettings | None":
        from atlas_ai.telemetry import LangfuseSettings

        if not (self.langfuse_host and self.langfuse_public_key and self.langfuse_secret_key):
            return None
        return LangfuseSettings(
            self.langfuse_host, self.langfuse_public_key, self.langfuse_secret_key
        )

    @property
    def jwks_url(self) -> str:
        return f"{self.core_url}/.well-known/jwks.json"

    def postgres(self, user: str, password: str) -> str:
        return (
            f"host={self.postgres_host} port={self.postgres_port} dbname={self.postgres_db}"
            f" user={user} password={password}"
        )

    @property
    def agent_conninfo(self) -> str:
        return self.postgres(self.agent_db_user, self.agent_db_password)

    @property
    def reader_conninfo(self) -> str:
        return self.postgres(self.agent_reader_user, self.agent_reader_password)

    @property
    def allowed_ollama_hosts(self) -> frozenset[str]:
        return frozenset(
            h.strip().lower() for h in self.ollama_allowed_hosts.split(",") if h.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
