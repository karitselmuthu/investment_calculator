"""Build the local RAG index from the committed knowledge/*.md rule docs.

Run this once (and again whenever the knowledge/ files change):

    python rag/ingest.py

It chunks each Markdown file by its `##` headings, embeds the chunks with a
local sentence-transformers model, and stores them in an on-disk ChromaDB
collection under knowledge/.index/ (git-ignored — rebuildable from the .md).

Nothing here calls a network service: the embedding model is downloaded once to
the local Hugging Face cache, and Chroma persists to a local directory.
"""

import glob
import os
import re
import sys

# Allow `python rag/ingest.py` from the project root.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common.config import (
    KNOWLEDGE_DIR, INDEX_DIR, CHROMA_COLLECTION, EMBED_MODEL, EMBED_DEVICE,
)


def _scheme_from_filename(path: str) -> str:
    """`knowledge/ppf_rules.md` -> `PPF`."""
    base = os.path.basename(path).replace("_rules.md", "").replace(".md", "")
    return base.upper()


def chunk_markdown(text: str) -> list[tuple[str, str]]:
    """Split a doc into (heading, body) chunks on `##` headings.

    Text before the first `##` (e.g. the `#` title) is ignored; each `##`
    section becomes one chunk whose text is 'Heading\n\nBody'.
    """
    chunks: list[tuple[str, str]] = []
    # Split keeping the heading lines; first element is the pre-heading preamble.
    parts = re.split(r"(?m)^##\s+(.+)$", text)
    # parts = [preamble, heading1, body1, heading2, body2, ...]
    for i in range(1, len(parts), 2):
        heading = parts[i].strip()
        body = parts[i + 1].strip() if i + 1 < len(parts) else ""
        if body:
            chunks.append((heading, body))
    return chunks


def build_index() -> int:
    """(Re)build the Chroma collection from knowledge/*.md. Returns chunk count."""
    import chromadb
    from sentence_transformers import SentenceTransformer

    md_files = sorted(glob.glob(os.path.join(KNOWLEDGE_DIR, "*.md")))
    if not md_files:
        raise SystemExit(f"No .md files found in {KNOWLEDGE_DIR}/")

    print(f"Loading embedding model '{EMBED_MODEL}' (first run downloads it)…")
    model = SentenceTransformer(EMBED_MODEL, device=EMBED_DEVICE)

    os.makedirs(INDEX_DIR, exist_ok=True)
    client = chromadb.PersistentClient(path=INDEX_DIR)
    # Rebuild from scratch so deletions in the .md are reflected.
    try:
        client.delete_collection(CHROMA_COLLECTION)
    except Exception:
        pass
    collection = client.create_collection(CHROMA_COLLECTION)

    ids, documents, embed_texts, metadatas = [], [], [], []
    for path in md_files:
        scheme = _scheme_from_filename(path)
        with open(path, encoding="utf-8") as f:
            for j, (heading, body) in enumerate(chunk_markdown(f.read())):
                ids.append(f"{scheme}-{j}")
                # Stored/displayed text stays clean; the embedded text is
                # prefixed with the scheme so a scheme-qualified question
                # ("PPF annual limit") matches the right chunk even when the
                # body never repeats the scheme name — otherwise the query
                # drifts to whichever chunk happens to mention "PPF".
                documents.append(f"{heading}\n\n{body}")
                embed_texts.append(f"{scheme} — {heading}\n\n{body}")
                metadatas.append({"scheme": scheme, "heading": heading, "source": os.path.basename(path)})

    print(f"Embedding {len(documents)} chunks from {len(md_files)} files…")
    embeddings = model.encode(embed_texts, normalize_embeddings=True).tolist()
    collection.add(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)

    print(f"Wrote {len(documents)} chunks to {INDEX_DIR} (collection '{CHROMA_COLLECTION}').")
    return len(documents)


if __name__ == "__main__":
    build_index()
