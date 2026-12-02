"""The real embedding model (downloaded once, then cached like Docling's)."""

import math

import pytest

from atlas_ingest.embeddings import Bm25Encoder, SentenceTransformerEmbedder


@pytest.fixture(scope="module")
def embedder() -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder(batch_size=2)


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_embeds_in_order_with_unit_vectors(embedder: SentenceTransformerEmbedder) -> None:
    texts = ["Annual leave is 25 days.", "The office opens at 9.", "Fees are paid monthly."]

    vectors = embedder.embed_documents(texts)

    assert len(vectors) == 3
    assert all(len(v) == embedder.dimension == 384 for v in vectors)
    assert all(math.isclose(math.hypot(*v), 1.0, rel_tol=1e-3) for v in vectors)
    # Batching doesn't change the result.
    assert vectors[2] == pytest.approx(embedder.embed_documents([texts[2]])[0], abs=1e-5)


def test_a_question_is_closest_to_the_passage_that_answers_it(
    embedder: SentenceTransformerEmbedder,
) -> None:
    passages = [
        "Everyone gets 25 days of annual leave a year.",
        "Invoices are sent on the first working day of each month.",
        "The data centre is in Frankfurt.",
    ]
    vectors = embedder.embed_documents(passages)

    question = embedder.embed_query("How many holiday days do I get?")

    scores = [cosine(question, v) for v in vectors]
    assert scores.index(max(scores)) == 0


def test_no_texts_no_vectors(embedder: SentenceTransformerEmbedder) -> None:
    assert embedder.embed_documents([]) == []


def test_counts_tokens_like_the_model(embedder: SentenceTransformerEmbedder) -> None:
    tokenizer = embedder.tokenizer()

    assert tokenizer.count("") == 0
    assert tokenizer.count("leave") == 1
    assert tokenizer.count("Everyone gets twenty-five days.") > 4
    assert embedder.max_tokens == 512


def test_bm25_weighs_the_words_a_query_shares_with_a_passage() -> None:
    encoder = Bm25Encoder()
    passage, other = encoder.encode_documents(
        ["Travel claims need form TE-12.", "Parental leave is 16 weeks."]
    )
    query = encoder.encode_query("Which form is TE-12?")
    assert set(query.values) == {1.0}
    assert set(query.indices) & set(passage.indices)
    assert not set(query.indices) & set(other.indices)
    assert encoder.encode_documents([]) == []
