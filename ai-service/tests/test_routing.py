import uuid

from atlas_ai.graph import NamedEntity
from atlas_ai.retrieval import Passage
from atlas_ai.routing import GraphAugmentedRetriever, QuestionRouter, Route

TENANT = uuid.uuid4()


class Finder:
    def __init__(self, *keys: str) -> None:
        self.found = [NamedEntity(k, k, 1) for k in keys]

    def named(self, tenant_id, question):
        return self.found


def test_simple_lookups_stay_with_vector_search() -> None:
    assert QuestionRouter(Finder()).decide(TENANT, "Who approves leave?").route is Route.VECTOR
    one = QuestionRouter(Finder("annual leave"))
    assert one.decide(TENANT, "How many days of annual leave?").route is Route.VECTOR


def test_relationship_questions_about_a_known_entity_go_to_the_graph() -> None:
    router = QuestionRouter(Finder("statement of work"))

    decision = router.decide(TENANT, "Who signs a contractor's statement of work?")

    assert decision.route is Route.GRAPH
    assert [e.key for e in decision.entities] == ["statement of work"]


def test_two_known_entities_go_to_the_graph() -> None:
    router = QuestionRouter(Finder("contractor", "sick pay"))

    assert router.decide(TENANT, "Sick pay for contractors?").route is Route.GRAPH


def passage(name: str, text: str) -> Passage:
    return Passage(name, name, (), (), None, text, 1.0)


class Fixed:
    def __init__(self, passages):
        self.passages = passages
        self.asked = None

    def retrieve(self, tenant_id, question):
        return self.passages

    def for_entities(self, tenant_id, keys):
        self.asked = keys
        return self.passages


def test_graph_passages_join_the_candidates_once() -> None:
    vector = Fixed([passage("a", "one"), passage("b", "two")])
    graph = Fixed([passage("b", "two"), passage("c", "three")])
    retriever = GraphAugmentedRetriever(vector, QuestionRouter(Finder("x", "y")), graph)

    found = retriever.retrieve(TENANT, "How do x and y relate?")

    assert [p.text for p in found] == ["one", "two", "three"]
    assert graph.asked == ["x", "y"]


def test_vector_routed_questions_never_query_the_graph() -> None:
    graph = Fixed([passage("c", "three")])
    retriever = GraphAugmentedRetriever(
        Fixed([passage("a", "one")]), QuestionRouter(Finder()), graph
    )

    assert [p.text for p in retriever.retrieve(TENANT, "anything")] == ["one"]
    assert graph.asked is None
