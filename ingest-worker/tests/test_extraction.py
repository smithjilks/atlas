from atlas_ingest.extraction import Entity, Extraction, LlmEntityExtractor, Relation, parse


def test_reads_entities_and_relations() -> None:
    extraction = parse(
        """Here you go:
        {"entities": [{"name": "Department head", "type": "role"},
                      {"name": "statement  of work", "type": "DOCUMENT"}],
         "relations": [{"source": "department head", "relation": "signs",
                        "target": "Statement of work"}]}"""
    )

    assert extraction.entities == (
        Entity("Department head", "ROLE"),
        Entity("statement of work", "DOCUMENT"),
    )
    assert extraction.relations == (Relation("Department head", "SIGNS", "statement of work"),)


def test_drops_unknown_types_and_dangling_relations() -> None:
    extraction = parse(
        """{"entities": [{"name": "HR portal", "type": "SYSTEM"},
                         {"name": "Blue", "type": "COLOUR"}],
            "relations": [{"source": "HR portal", "relation": "is", "target": "Blue"},
                          {"source": "HR portal", "relation": "is", "target": "HR portal"}]}"""
    )

    assert extraction == Extraction((Entity("HR portal", "SYSTEM"),), ())


def test_relation_types_become_upper_snake_case() -> None:
    extraction = parse(
        """{"entities": [{"name": "a", "type": "TEAM"}, {"name": "b", "type": "TOPIC"}],
            "relations": [{"source": "a", "relation": "reports to (by email)", "target": "b"}]}"""
    )

    assert extraction.relations[0].type == "REPORTS_TO_BY_EMAIL"


def test_a_reply_that_is_not_json_yields_nothing() -> None:
    assert parse("I can't help with that.") == Extraction()
    assert parse("{not json}") == Extraction()


def test_the_extractor_sends_the_passage() -> None:
    class Model:
        def complete(self, system: str, prompt: str) -> str:
            self.prompt = prompt
            return '{"entities": [{"name": "Legal", "type": "TEAM"}], "relations": []}'

    model = Model()

    extraction = LlmEntityExtractor(model).extract("Report bribes to Legal.")

    assert "Report bribes to Legal." in model.prompt
    assert extraction.entities == (Entity("Legal", "TEAM"),)
