"""Query the local RAG index and answer rule questions, grounded in retrieved
chunks and guardrailed on the way out.

Grounding guardrail: if no retrieved chunk clears the similarity threshold
(``RAG_MIN_SIMILARITY``), we refuse rather than let the model improvise — an
out-of-scope question gets "I don't have a rule covering that" instead of a
plausible-sounding hallucination.

The heavy dependencies (chromadb, sentence-transformers) are imported lazily so
that importing this module — or running the rest of the app — never requires the
optional AI extras.
"""

import os
from dataclasses import dataclass

from common.config import (
    INDEX_DIR, CHROMA_COLLECTION, EMBED_MODEL, EMBED_DEVICE,
    RAG_MIN_SIMILARITY, RAG_TOP_K,
)
from common.guardrails import validate_llm_output, DISCLAIMER
from common import llm

# Lazily-initialised singletons (loading the embedding model is slow).
_model = None
_collection = None


@dataclass
class Chunk:
    text: str
    scheme: str
    heading: str
    source: str
    similarity: float


class IndexMissingError(RuntimeError):
    """Raised when the on-disk index hasn't been built yet."""


def index_exists() -> bool:
    return os.path.isdir(INDEX_DIR) and bool(os.listdir(INDEX_DIR))


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(EMBED_MODEL, device=EMBED_DEVICE)
    return _model


def _get_collection():
    global _collection
    if _collection is None:
        if not index_exists():
            raise IndexMissingError(
                "The rules index hasn't been built yet. Run `python rag/ingest.py` "
                "once to build it from the knowledge/ folder."
            )
        import chromadb
        client = chromadb.PersistentClient(path=INDEX_DIR)
        _collection = client.get_collection(CHROMA_COLLECTION)
    return _collection


def search(question: str, k: int = RAG_TOP_K) -> list[Chunk]:
    """Return up to ``k`` chunks whose cosine similarity clears the threshold,
    most similar first. May be empty (nothing relevant)."""
    collection = _get_collection()
    q_emb = _get_model().encode([question], normalize_embeddings=True).tolist()
    res = collection.query(query_embeddings=q_emb, n_results=k)

    docs = res["documents"][0]
    metas = res["metadatas"][0]
    dists = res["distances"][0]  # cosine distance = 1 - cosine similarity

    chunks: list[Chunk] = []
    for doc, meta, dist in zip(docs, metas, dists):
        similarity = 1.0 - dist
        if similarity >= RAG_MIN_SIMILARITY:
            chunks.append(Chunk(
                text=doc, scheme=meta.get("scheme", ""), heading=meta.get("heading", ""),
                source=meta.get("source", ""), similarity=similarity,
            ))
    return chunks


_REFUSAL = (
    "I don't have a rule covering that in the PPF / EPF / NPS / APY knowledge base. "
    "Try rephrasing, or ask about contribution limits, interest, maturity, tax, or "
    "withdrawals for one of those schemes." + DISCLAIMER
)

_SYSTEM = (
    "You answer questions about Indian retirement-savings scheme rules (PPF, EPF, "
    "NPS, APY) using ONLY the reference passages provided. If the passages don't "
    "contain the answer, say you don't know — do not use outside knowledge or "
    "guess. Be concise and factual. Do not give personalised financial advice."
)


def answer(question: str) -> tuple[str, list[Chunk]]:
    """Retrieve, ground-check, and answer. Returns (answer_text, sources).

    If nothing clears the similarity threshold, returns a grounded refusal and an
    empty source list — without calling the model.
    """
    chunks = search(question)
    if not chunks:
        return _REFUSAL, []

    context = "\n\n".join(f"[{c.scheme} — {c.heading}]\n{c.text}" for c in chunks)
    prompt = (
        f"Reference passages:\n\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer using only the passages above."
    )
    raw = llm.generate(prompt, system=_SYSTEM)
    # No specific figures are pre-approved here, so pass an empty allowed set:
    # any rupee amount the model quotes must have come from the passages, which
    # is acceptable for rules Q&A — so we only enforce the advice/disclaimer
    # checks by allowing the numbers found in the retrieved context.
    allowed = {tok for c in chunks for tok in _numbers_in(c.text)}
    ok, cleaned = validate_llm_output(raw, allowed)
    return cleaned, chunks


def _numbers_in(text: str) -> set[str]:
    import re
    return set(re.findall(r"[\d,]{2,}", text))
