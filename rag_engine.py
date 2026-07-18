"""
rag_engine.py
-------------
Retrieval-Augmented Generation engine (Bootcamp Week 6).

  - Chunking:              _chunk_markdown() splits each knowledge_base/*.md
                            file into overlapping, paragraph-aligned chunks.
  - Embeddings:             ChromaDB's SentenceTransformerEmbeddingFunction
                            (all-MiniLM-L6-v2) embeds every chunk locally —
                            no separate embeddings API or key required.
  - Vector database:        ChromaDB (persisted to disk) stores and indexes
                            those vectors for similarity search.
  - Retrieval optimization: chunks are tagged with a `role` metadata field,
                            so retrieval can combine semantic similarity with
                            an optional exact-match filter (hybrid search) —
                            see agents.py, where the AnalystAgent's tool
                            decides per-call whether to filter by role.

This module knows nothing about Streamlit or LLM prompting — it is a plain,
reusable retrieval library, which is what makes it easy to unit test on its
own (see tests/ in the README for how to do that).
"""

import os
import re

import chromadb
from chromadb.utils import embedding_functions

KB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chroma_db")
COLLECTION_NAME = "career_knowledge_base"
# ChromaDB's built-in default embedding function runs all-MiniLM-L6-v2 through
# ONNX Runtime (no PyTorch/sentence-transformers needed) — a much lighter,
# deployment-friendly footprint for a free-tier host, at the same embedding
# quality. The model (~90MB) downloads once on first run and is then cached.
_embedding_fn = None


def _get_embedding_fn():
    global _embedding_fn
    if _embedding_fn is None:
        _embedding_fn = embedding_functions.DefaultEmbeddingFunction()
    return _embedding_fn


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
def _chunk_markdown(text: str, role_slug: str, chunk_size: int = 800, overlap: int = 150) -> list:
    """
    Splits markdown into ~chunk_size-character chunks on paragraph (blank-line)
    boundaries, then stitches a small overlap from the tail of the previous
    chunk onto the front of the next one, so a fact that lands right on a
    chunk boundary doesn't get orphaned from its context.
    """
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    raw_chunks, current = [], ""
    for para in paragraphs:
        if current and len(current) + len(para) > chunk_size:
            raw_chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        raw_chunks.append(current)

    overlapped = []
    for i, chunk in enumerate(raw_chunks):
        if i > 0:
            tail = raw_chunks[i - 1][-overlap:]
            chunk = f"...{tail}\n\n{chunk}"
        overlapped.append(chunk)

    return [{"text": c, "role": role_slug} for c in overlapped]


# ---------------------------------------------------------------------------
# Index build / access
# ---------------------------------------------------------------------------
def _client():
    os.makedirs(DB_DIR, exist_ok=True)
    return chromadb.PersistentClient(path=DB_DIR)


def build_index(force: bool = False):
    """Ingests every knowledge_base/*.md file into the Chroma collection. Idempotent."""
    client = _client()
    existing_names = [c.name for c in client.list_collections()]

    if COLLECTION_NAME in existing_names and not force:
        collection = client.get_collection(COLLECTION_NAME, embedding_function=_get_embedding_fn())
        if collection.count() > 0:
            return collection
        client.delete_collection(COLLECTION_NAME)
    elif COLLECTION_NAME in existing_names and force:
        client.delete_collection(COLLECTION_NAME)

    collection = client.create_collection(COLLECTION_NAME, embedding_function=_get_embedding_fn())

    docs, metadatas, ids = [], [], []
    for fname in sorted(os.listdir(KB_DIR)):
        if not fname.endswith(".md"):
            continue
        role_slug = fname[:-3]
        with open(os.path.join(KB_DIR, fname), encoding="utf-8") as f:
            raw = f.read()
        for i, chunk in enumerate(_chunk_markdown(raw, role_slug)):
            docs.append(chunk["text"])
            metadatas.append({"role": chunk["role"], "source": fname})
            ids.append(f"{role_slug}-{i}")

    if docs:
        collection.add(documents=docs, metadatas=metadatas, ids=ids)
    return collection


def retrieve(query: str, role_filter: str = None, k: int = 4) -> list:
    """Semantic search over the knowledge base, optionally filtered to one role slug."""
    collection = build_index()
    where = {"role": role_filter} if role_filter else None
    n_results = min(k, max(collection.count(), 1))
    results = collection.query(query_texts=[query], n_results=n_results, where=where)

    hits = []
    docs = results.get("documents") or [[]]
    metas = results.get("metadatas") or [[]]
    dists = results.get("distances") or [[]]
    for doc, meta, dist in zip(docs[0], metas[0], dists[0]):
        hits.append({"text": doc, "role": meta.get("role"), "score": round(1 - dist, 3)})
    return hits


# ---------------------------------------------------------------------------
# Role helpers (slug <-> display name)
# ---------------------------------------------------------------------------
def role_slugs() -> list:
    return sorted(f[:-3] for f in os.listdir(KB_DIR) if f.endswith(".md"))


_DISPLAY_OVERRIDES = {"genai": "GenAI", "ml": "ML", "ai": "AI"}


def slug_to_display(slug: str) -> str:
    words = [_DISPLAY_OVERRIDES.get(w, w.title()) for w in slug.split("_")]
    return " ".join(words)


def display_to_slug(display: str) -> str:
    return display.lower().replace(" ", "_")


def available_roles() -> list:
    return [slug_to_display(s) for s in role_slugs()]
