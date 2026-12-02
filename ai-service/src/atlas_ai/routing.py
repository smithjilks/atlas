"""Deciding which questions go to the graph as well as the vector index.

A graph lookup costs a few Neo4j queries and adds candidates the re-ranker has to score, so a
simple lookup ("how many days of annual leave do I get?") skips it. A question goes to the graph
when it names an entity the graph knows and asks about a relationship (who does what, which
team, what another document says about it), or names two such entities, which is a question
about how they connect. No model call: the rules read the question and the graph's entity names.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from atlas_ai.graph import NamedEntity
from atlas_ai.retrieval import Passage, Retriever

_RELATIONSHIP = re.compile(
    r"\b(who|whose|whom|which (team|role|person|people)|approv\w*|sign\w*|own\w*|responsib\w*"
    r"|report\w* to|contact|handles?|decides?|compar\w*|differ\w*|both|besides|same|also"
    r"|beyond|on top|in lieu)\b",
    re.IGNORECASE,
)


class Route(StrEnum):
    VECTOR = "vector"
    GRAPH = "graph"


@dataclass(frozen=True)
class Decision:
    route: Route
    entities: tuple[NamedEntity, ...] = ()


class EntityFinder(Protocol):
    def named(self, tenant_id: UUID, question: str) -> list[NamedEntity]: ...


class QuestionRouter:
    def __init__(self, finder: EntityFinder) -> None:
        self._finder = finder

    def decide(self, tenant_id: UUID, question: str) -> Decision:
        entities = tuple(self._finder.named(tenant_id, question))
        relational = len(entities) >= 2 or (
            len(entities) == 1 and _RELATIONSHIP.search(question) is not None
        )
        return Decision(Route.GRAPH if relational else Route.VECTOR, entities)


class GraphPassages(Protocol):
    def for_entities(self, tenant_id: UUID, keys: list[str]) -> list[Passage]: ...


class GraphAugmentedRetriever:
    """The vector search's candidates, plus, for a question routed to the graph, the passages
    the graph reaches that the search missed. The re-ranker after it picks among them all."""

    def __init__(self, inner: Retriever, router: QuestionRouter, graph: GraphPassages) -> None:
        self._inner = inner
        self._router = router
        self._graph = graph

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        found = self._inner.retrieve(tenant_id, question)
        decision = self._router.decide(tenant_id, question)
        if decision.route is Route.VECTOR:
            return found
        seen = {(p.document_id, p.text) for p in found}
        extra = [
            p
            for p in self._graph.for_entities(tenant_id, [e.key for e in decision.entities])
            if (p.document_id, p.text) not in seen
        ]
        return found + extra
