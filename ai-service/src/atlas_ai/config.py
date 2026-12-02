"""Service configuration, read from environment variables (twelve-factor)."""

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Service discovery: register with Consul so the gateway can route to lb://ai-service.
    consul_enabled: bool = True
    consul_host: str = Field("localhost", validation_alias=_shared("CONSUL_HOST"))
    consul_port: int = Field(8500, validation_alias=_shared("CONSUL_PORT"))
    # The address other services, and Consul's health check, reach this instance at. Unset, it is
    # this machine's outbound address (like Spring Cloud Consul), since Consul runs in Docker.
    advertise_host: str | None = None
    instance_id: str | None = None

    @property
    def jwks_url(self) -> str:
        return f"{self.core_url}/.well-known/jwks.json"

    @property
    def allowed_ollama_hosts(self) -> frozenset[str]:
        return frozenset(
            h.strip().lower() for h in self.ollama_allowed_hosts.split(",") if h.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
