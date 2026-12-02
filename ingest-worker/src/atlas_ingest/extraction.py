"""Entities and the relations between them, read from a chunk of text by a language model.

The graph answers questions that chain facts across documents ("who signs a contractor's
statement of work, and how much can they approve?"), which vector search finds only half of.
Extraction costs a model call per chunk, so it runs once, at indexing time.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Protocol

from atlas_ingest.models import TextModel

logger = logging.getLogger(__name__)

ENTITY_TYPES = (
    "PERSON",
    "ROLE",
    "TEAM",
    "ORGANIZATION",
    "GROUP",
    "SYSTEM",
    "DOCUMENT",
    "LOCATION",
    "TOPIC",
)
_RELATION = re.compile(r"[^A-Z0-9]+")
_MAX_NAME = 80

SYSTEM_PROMPT = f"""You build a knowledge graph from a company's internal documents.

From the passage, list the entities it names and the relations it states between them.

Entity types:
- PERSON: a named person.
- ROLE: a job or position, such as "department head" or "engineering manager on call".
- TEAM: a team or function, such as "People team", "Security team", "Legal", "Procurement".
- ORGANIZATION: a company, authority or outside body.
- GROUP: a kind of people the rules apply to, such as "contractors" or "on-call engineers".
- SYSTEM: a tool, app or system, such as "HR portal" or "expenses tool".
- DOCUMENT: a policy, guide, form, contract or other document, such as "travel and expenses
  policy" or "statement of work".
- LOCATION: an office, site, city or country.
- TOPIC: a benefit, process, allowance or rule people ask about, such as "annual leave",
  "change freeze" or "learning budget".

Rules:
- Use the name as the passage writes it, singular, without "the" or "your".
- Relations are short verbs in UPPER_SNAKE_CASE, from source to target, such as APPROVES,
  OWNS, SIGNS, REPORTS_TO, APPLIES_TO, MANAGED_IN, PAID_THROUGH, REPORT_TO, LOCATED_IN.
- Only relations the passage states. Each relation's source and target must be listed
  entities.
- Skip generic words ("employee", "Larkspur" as the company itself) unless the passage is
  about them.

Answer with JSON only, no prose:
{{"entities": [{{"name": "...", "type": "one of {", ".join(ENTITY_TYPES)}"}}],
 "relations": [{{"source": "...", "relation": "...", "target": "..."}}]}}"""


@dataclass(frozen=True)
class Entity:
    name: str
    type: str


@dataclass(frozen=True)
class Relation:
    source: str
    type: str
    target: str


@dataclass(frozen=True)
class Extraction:
    entities: tuple[Entity, ...] = ()
    relations: tuple[Relation, ...] = ()

    def to_json(self) -> dict:
        return {
            "entities": [{"name": e.name, "type": e.type} for e in self.entities],
            "relations": [
                {"source": r.source, "relation": r.type, "target": r.target} for r in self.relations
            ],
        }


class EntityExtractor(Protocol):
    def extract(self, text: str) -> Extraction: ...


class LlmEntityExtractor:
    def __init__(self, model: TextModel) -> None:
        self._model = model

    def extract(self, text: str) -> Extraction:
        reply = self._model.complete(SYSTEM_PROMPT, f"<passage>\n{text}\n</passage>")
        return parse(reply)


def parse(reply: str) -> Extraction:
    """The model's JSON, cleaned up: unknown types and relations between entities it didn't list
    are dropped. A reply that isn't JSON yields nothing rather than failing the document."""
    start, end = reply.find("{"), reply.rfind("}")
    try:
        body = json.loads(reply[start : end + 1]) if start != -1 else {}
    except json.JSONDecodeError:
        logger.warning("Entity extraction returned something other than JSON; skipped")
        return Extraction()
    entities: dict[str, Entity] = {}
    for item in body.get("entities") or []:
        if not isinstance(item, dict):
            continue
        name = _name(item.get("name"))
        kind = str(item.get("type", "")).strip().upper()
        if name and kind in ENTITY_TYPES:
            entities.setdefault(name.lower(), Entity(name, kind))
    relations: dict[tuple[str, str, str], Relation] = {}
    for item in body.get("relations") or []:
        if not isinstance(item, dict):
            continue
        source = entities.get(_name(item.get("source")).lower())
        target = entities.get(_name(item.get("target")).lower())
        kind = _RELATION.sub("_", str(item.get("relation", "")).upper()).strip("_")[:40]
        if source and target and kind and source != target:
            relations.setdefault(
                (source.name, kind, target.name), Relation(source.name, kind, target.name)
            )
    return Extraction(tuple(entities.values()), tuple(relations.values()))


def from_json(body: dict) -> Extraction:
    """An extraction saved with to_json, checked again on the way in."""
    return parse(json.dumps(body))


def _name(value: object) -> str:
    return " ".join(str(value or "").split())[:_MAX_NAME]
