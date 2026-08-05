"""Central configuration for the optional local AI features.

Everything here targets the user's own machine — a local Ollama server and a
local vector index. Nothing calls a paid cloud API and no secret is ever
required, so this file is safe to commit. Each value can be overridden with an
environment variable for per-machine tweaks without editing the code.
"""

import os

# --- Ollama (local LLM runtime) -------------------------------------------
# Install once with `brew install ollama` (or see ollama.com), then
# `ollama pull <model>` and `ollama serve`. Default host/port is the Ollama
# standard. If the server isn't running, AI features simply hide themselves.
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
OLLAMA_TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "60"))

# --- RAG (local retrieval over knowledge/*.md) ----------------------------
# Sentence-Transformers model used to embed both the rule chunks and the
# user's question. Small, CPU-friendly, downloaded once to the HF cache.
EMBED_MODEL = os.environ.get("EMBED_MODEL", "all-MiniLM-L6-v2")

# Device the embedding model runs on. Defaults to CPU on purpose: the model is
# tiny, so CPU is fast enough, and it keeps the embedder off the GPU where it
# would otherwise contend with Ollama's LLM for VRAM. On an Apple GPU (MPS) that
# contention surfaces as Metal out-of-memory errors that silently corrupt the
# query embedding, making every retrieval score ~-1 and every answer a refusal.
# Set EMBED_DEVICE=mps or cuda to override if you have headroom.
EMBED_DEVICE = os.environ.get("EMBED_DEVICE", "cpu")

# On-disk ChromaDB index. Rebuildable at any time from knowledge/*.md via
# `python rag/ingest.py`, so it is git-ignored rather than committed.
KNOWLEDGE_DIR = os.environ.get("KNOWLEDGE_DIR", "knowledge")
INDEX_DIR = os.environ.get("INDEX_DIR", os.path.join(KNOWLEDGE_DIR, ".index"))
CHROMA_COLLECTION = "scheme_rules"

# Minimum cosine similarity a retrieved chunk must reach to be trusted. Below
# this the retriever returns nothing and the answer becomes a grounded refusal
# rather than an invented one. Tuned for the all-MiniLM-L6-v2 model, whose
# cosine scores are compressed: on this knowledge base, on-topic chunks score
# ~0.13-0.25 while off-topic questions score strongly negative (~-0.9), so 0.10
# cleanly separates them. Retune if you change EMBED_MODEL.
RAG_MIN_SIMILARITY = float(os.environ.get("RAG_MIN_SIMILARITY", "0.10"))
RAG_TOP_K = int(os.environ.get("RAG_TOP_K", "4"))
