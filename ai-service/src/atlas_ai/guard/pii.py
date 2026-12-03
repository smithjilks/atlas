"""Masking personal data with Presidio, so it doesn't go to the workspace's model provider in a
question, or out to a reader in an answer.

Which kinds are masked is a setting per direction. By default, questions lose identifiers a
member might paste (cards, bank accounts, national ids, emails, phone numbers) before they reach
the provider; answers lose the financial and national ids only, as business emails and phone
numbers in handbooks are what members ask for. Names and places are never masked: questions are
about people, and the documents are the workspace's own.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

# Presidio logs every recognizer it loads at INFO.
logging.getLogger("presidio-analyzer").setLevel(logging.WARNING)

INPUT_ENTITIES = (
    "CREDIT_CARD",
    "IBAN_CODE",
    "US_SSN",
    "US_BANK_NUMBER",
    "US_PASSPORT",
    "UK_NHS",
    "CRYPTO",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
)
OUTPUT_ENTITIES = (
    "CREDIT_CARD",
    "IBAN_CODE",
    "US_SSN",
    "US_BANK_NUMBER",
    "US_PASSPORT",
    "UK_NHS",
    "CRYPTO",
)


@dataclass(frozen=True)
class Masked:
    text: str
    # The kinds found, e.g. ("CREDIT_CARD",); empty when nothing was masked.
    found: tuple[str, ...]


class PiiMasker:
    def __init__(self, entities: Sequence[str], spacy_model: str = "en_core_web_sm") -> None:
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_anonymizer import AnonymizerEngine

        engine = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": spacy_model}],
            }
        ).create_engine()
        self._analyzer = AnalyzerEngine(nlp_engine=engine, supported_languages=["en"])
        supported = set(self._analyzer.get_supported_entities("en"))
        unknown = [e for e in entities if e not in supported]
        if unknown:
            raise ValueError(f"Presidio doesn't recognise {', '.join(unknown)}")
        self._entities = list(entities)
        self._anonymizer = AnonymizerEngine()

    def mask(self, text: str) -> Masked:
        if not text.strip() or not self._entities:
            return Masked(text, ())
        results = self._analyzer.analyze(
            text, language="en", entities=self._entities, score_threshold=0.4
        )
        if not results:
            return Masked(text, ())
        anonymized = self._anonymizer.anonymize(text=text, analyzer_results=results)
        return Masked(anonymized.text, tuple(sorted({r.entity_type for r in results})))
