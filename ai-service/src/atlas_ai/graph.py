"""Graph retrieval: passages reached through the entities a question names, in the knowledge graph
the ingestion worker builds in Neo4j.

Vector search finds passages that look like the question. A question that chains facts ("who
signs a contractor's statement of work, and how much can they approve?") needs a second passage
that doesn't: the procurement table never mentions contractors. The graph links the two through
the entity they share (department head), so the second passage is one hop away.

Finding the entities needs no model call: the question's word sequences are normalised the way
the worker normalised entity names, and looked up by key. The queries are fixed Cypher templates
with parameters; nothing from the question becomes Cypher.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from neo4j import Driver
from qdrant_client import QdrantClient

from atlas_ai.retrieval import EVERYONE, Passage, passage

# The longest entity name, in words, looked for in a question.
MAX_NAME_WORDS = 6
_ARTICLES = {"the", "a", "an", "your", "our", "their", "its"}
_SUFFIXES = {"team", "department"}
_NOT_PLURAL = ("ss", "us", "is", "ics")
# Words that never name an entity on their own, however the graph spelled one.
_STOP = {
    "i", "me", "my", "we", "us", "you", "it", "is", "are", "be", "do", "does", "can", "how",
    "what", "when", "where", "who", "which", "why", "and", "or", "of", "to", "in", "on", "for",
    "with", "by", "at", "if", "much", "many", "long", "get", "need", "must",
}  # fmt: skip


def normalise(name: str) -> str:
    """The worker's entity-name normalisation (atlas_ingest.entities); keep them in step."""
    words = re.sub(r"[^0-9a-z]+", " ", name.lower().replace("'s ", " ")).split()
    while words and words[0] in _ARTICLES:
        words = words[1:]
    if len(words) > 1 and words[-1] in _SUFFIXES:
        words = words[:-1]
    if words:
        words[-1] = _singular(words[-1])
    return " ".join(words)


def _singular(word: str) -> str:
    if len(word) <= 3 or not word.endswith("s") or word.endswith(_NOT_PLURAL):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1]


def candidate_names(question: str) -> list[str]:
    """Every run of up to MAX_NAME_WORDS words in the question, normalised."""
    words = re.sub(r"[^0-9a-z' -]+", " ", question.lower()).replace("-", " ").split()
    names: set[str] = set()
    for size in range(1, MAX_NAME_WORDS + 1):
        for start in range(len(words) - size + 1):
            name = normalise(" ".join(words[start : start + size]))
            if name and name not in _STOP:
                names.add(name)
    return sorted(names)


@dataclass(frozen=True)
class NamedEntity:
    key: str
    name: str
    mentions: int


_NAMED = """
MATCH (e:Entity {tenant_id: $tenant})
WHERE e.key IN $names
RETURN e.key AS key, e.name AS name, COUNT { (e)-[:MENTIONED_IN]->() } AS mentions
"""

# Facts stated about a named entity: the chunks its relations came from.
_DIRECT = """
MATCH (e:Entity {tenant_id: $tenant})-[r:RELATED]-(:Entity)
WHERE e.key IN $keys
RETURN r.chunk_id AS chunk, count(*) AS weight
"""

# One hop further: facts about the entities a named entity is related to, skipping hubs (an
# entity half the corpus mentions links everything to everything).
_BRIDGED = """
MATCH (e:Entity {tenant_id: $tenant})-[:RELATED]-(m:Entity)-[r:RELATED]-(x:Entity)
WHERE e.key IN $keys AND NOT m.key IN $keys AND x <> e
  AND COUNT { (m)-[:MENTIONED_IN]->() } <= $max_mentions
RETURN r.chunk_id AS chunk, count(DISTINCT m) AS weight
"""

# The relations on the shortest paths joining two named entities.
_JOINING = """
MATCH (e:Entity {tenant_id: $tenant})
WHERE e.key IN $keys
WITH collect(e) AS named
UNWIND named AS a
UNWIND named AS b
WITH a, b WHERE a.key < b.key
MATCH p = allShortestPaths((a)-[:RELATED*..3]-(b))
WHERE all(n IN nodes(p) WHERE n.tenant_id = $tenant)
UNWIND relationships(p) AS r
RETURN r.chunk_id AS chunk, count(*) AS weight
"""


class GraphSearch:
    """Runs the graph queries for one tenant; every pattern is anchored on the tenant's own
    entities, and relations only join entities of one tenant."""

    def __init__(self, driver: Driver, max_mentions: int = 12, database: str | None = None):
        self._driver = driver
        self._max_mentions = max_mentions
        self._database = database

    def named(self, tenant_id: UUID, question: str) -> list[NamedEntity]:
        """The tenant's entities the question names, most specific first: a name inside a
        longer one that also matched ("head" in "department head") is dropped, and so are hubs."""
        records = self._query(_NAMED, tenant=str(tenant_id), names=candidate_names(question))
        found = [NamedEntity(r["key"], r["name"], r["mentions"]) for r in records]
        found = [e for e in found if e.mentions <= self._max_mentions]
        return [
            e
            for e in found
            if not any(e.key != o.key and f" {e.key} " in f" {o.key} " for o in found)
        ]

    def chunks(self, tenant_id: UUID, keys: Sequence[str], limit: int) -> list[str]:
        """Chunk ids reached from the named entities, best first: on a path joining two of them,
        then stated about one of them, then one hop further."""
        if not keys:
            return []
        params = {"tenant": str(tenant_id), "keys": list(keys)}
        scores: dict[str, float] = defaultdict(float)
        tiers = [(_DIRECT, 2.0), (_BRIDGED, 1.0)]
        if len(keys) > 1:
            tiers.insert(0, (_JOINING, 3.0))
        for query, tier in tiers:
            records = self._query(query, max_mentions=self._max_mentions, **params)
            for record in records:
                chunk = record["chunk"]
                # A tier always outranks the next; within one, more links rank higher.
                scores[chunk] = max(scores[chunk], tier + 1 - 1 / (1 + record["weight"]))
        return sorted(scores, key=scores.__getitem__, reverse=True)[:limit]

    def _query(self, query: str, **params) -> list:
        records, _, _ = self._driver.execute_query(query, params, database_=self._database)
        return records


class GraphRetriever:
    """Passages for the chunks the graph reaches, read from the vector index by id, and only the
    tenant's own: the payload's tenant and groups are checked again."""

    def __init__(
        self,
        search: GraphSearch,
        client: QdrantClient,
        collection: str,
        limit: int = 10,
        groups: Sequence[str] = (EVERYONE,),
    ) -> None:
        self._search = search
        self._client = client
        self._collection = collection
        self._limit = limit
        self._groups = set(groups)

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        keys = [e.key for e in self._search.named(tenant_id, question)]
        return self.for_entities(tenant_id, keys)

    def for_entities(self, tenant_id: UUID, keys: Sequence[str]) -> list[Passage]:
        return self.passages(tenant_id, self._search.chunks(tenant_id, keys, self._limit))

    def passages(self, tenant_id: UUID, chunk_ids: Sequence[str]) -> list[Passage]:
        if not chunk_ids or not self._client.collection_exists(self._collection):
            return []
        points = self._client.retrieve(self._collection, list(chunk_ids), with_payload=True)
        by_id = {str(p.id): p.payload or {} for p in points}
        found = []
        for rank, chunk in enumerate(chunk_ids):
            payload = by_id.get(chunk)
            if (
                payload is not None
                and payload.get("tenant_id") == str(tenant_id)
                and self._groups & set(payload.get("acl_groups") or ())
            ):
                found.append(passage(1 / (1 + rank), payload))
        return found
