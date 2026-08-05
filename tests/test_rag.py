"""Tests for the RAG layer — chunking, index build, retrieval, and grounding.

The retrieval tests need the optional AI extras (chromadb, sentence-transformers).
They build a fresh index in a temp dir and are skipped automatically if the deps
aren't installed, so the suite still runs on a bare checkout.

Run with:  python -m pytest tests/test_rag.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from rag.ingest import chunk_markdown  # noqa: E402 — dependency-free, always testable


# --- Chunking (no heavy deps) ----------------------------------------------

def test_chunk_markdown_splits_on_h2():
    md = "# Title\n\nintro\n\n## First\nbody one\n\n## Second\nbody two\n"
    chunks = chunk_markdown(md)
    headings = [h for h, _ in chunks]
    assert headings == ["First", "Second"]
    assert chunks[0][1] == "body one"


def test_chunk_markdown_ignores_preamble_without_h2():
    assert chunk_markdown("# Title\n\njust intro, no sections") == []


# --- Retrieval (needs chromadb + sentence-transformers) --------------------

_HEAVY_DEPS = True
try:
    import chromadb  # noqa: F401
    import sentence_transformers  # noqa: F401
except ImportError:
    _HEAVY_DEPS = False

needs_deps = pytest.mark.skipif(not _HEAVY_DEPS, reason="AI extras not installed")


@pytest.fixture(scope="module")
def built_index(tmp_path_factory, monkeypatch_module):
    """Build a real index in a temp dir against the real knowledge/ folder."""
    idx = tmp_path_factory.mktemp("index")
    monkeypatch_module.setenv("INDEX_DIR", str(idx))
    # Re-import config/ingest so they pick up the patched INDEX_DIR.
    import importlib
    import common.config as cfg
    importlib.reload(cfg)
    import rag.ingest as ingest
    importlib.reload(ingest)
    ingest.build_index()
    import rag.retriever as retriever
    importlib.reload(retriever)
    return retriever


@pytest.fixture(scope="module")
def monkeypatch_module():
    from _pytest.monkeypatch import MonkeyPatch
    mp = MonkeyPatch()
    yield mp
    mp.undo()


@needs_deps
def test_retrieves_ppf_cap(built_index):
    chunks = built_index.search("What is the PPF annual deposit limit?")
    assert chunks, "expected at least one relevant chunk"
    top = chunks[0]
    assert top.scheme == "PPF"
    assert "1,50,000" in " ".join(c.text for c in chunks)


@needs_deps
def test_out_of_scope_returns_no_chunks(built_index):
    # A question with no rule coverage should clear nothing above threshold.
    chunks = built_index.search("What is the weather in Chennai tomorrow?")
    assert chunks == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
