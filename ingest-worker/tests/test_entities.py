import uuid
from typing import ClassVar

import pytest

from atlas_ingest.entities import EntityResolver, normalise


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("The People Team", "people"),
        ("people", "people"),
        ("on-call engineers", "on call engineer"),
        ("On call engineer", "on call engineer"),
        ("Department heads", "department head"),
        ("your manager's approval", "manager approval"),
        ("Policies", "policy"),
        ("business", "business"),
        ("status", "status"),
        ("analytics", "analytics"),
        ("Legal", "legal"),
        ("team", "team"),
    ],
)
def test_normalised_names(name: str, expected: str) -> None:
    assert normalise(name) == expected


class Embedder:
    """Names map to fixed unit vectors: paraphrases share one."""

    VECTORS: ClassVar[dict[str, list[float]]] = {
        "HR portal": [1.0, 0.0, 0.0],
        "human resources portal": [0.96, 0.28, 0.0],
        "primary on-call engineer": [0.0, 1.0, 0.0],
        "secondary on-call engineer": [0.0, 0.93, 0.367],
        "expenses tool": [0.0, 0.0, 1.0],
    }

    def embed_documents(self, texts):
        return [self.VECTORS[t] for t in texts]


class Known:
    def __init__(self, keys=(), closest=None):
        self.keys, self.match = set(keys), closest

    def existing(self, tenant_id, keys):
        return self.keys & set(keys)

    def closest(self, tenant_id, type, vector, min_similarity):
        return self.match


TENANT = uuid.uuid4()


def test_paraphrases_of_one_type_become_one_entity() -> None:
    resolver = EntityResolver(Embedder(), Known())

    resolution = resolver.resolve(
        TENANT, [("HR portal", "SYSTEM"), ("human resources portal", "SYSTEM")]
    )

    assert resolution.keys == {"HR portal": "hr portal", "human resources portal": "hr portal"}
    assert list(resolution.vectors) == ["hr portal"]


def test_close_but_different_names_stay_apart() -> None:
    resolver = EntityResolver(Embedder(), Known())

    resolution = resolver.resolve(
        TENANT,
        [("primary on-call engineer", "ROLE"), ("secondary on-call engineer", "ROLE")],
    )

    assert set(resolution.keys.values()) == {
        "primary on call engineer",
        "secondary on call engineer",
    }


def test_paraphrases_of_different_types_stay_apart() -> None:
    resolution = EntityResolver(Embedder(), Known()).resolve(
        TENANT, [("HR portal", "SYSTEM"), ("human resources portal", "DOCUMENT")]
    )

    assert len(set(resolution.keys.values())) == 2


def test_names_join_entities_already_in_the_graph() -> None:
    resolver = EntityResolver(Embedder(), Known(keys={"expenses tool"}, closest="hr portal"))

    resolution = resolver.resolve(
        TENANT, [("Expenses tool", "SYSTEM"), ("human resources portal", "SYSTEM")]
    )

    assert resolution.keys == {
        "Expenses tool": "expenses tool",
        "human resources portal": "hr portal",
    }
    assert resolution.vectors == {}
