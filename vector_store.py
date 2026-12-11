"""FAISS vector search over document chunks."""

import json
from pathlib import Path

import faiss
import numpy as np

from config import DEFAULT_TOP_K, EMBEDDING_DIM
from embedder import embed_texts


def build_index(chunks, progress=None, batch_size=64):
    """Embed every chunk and put the vectors into a FAISS index.

    `progress(done, total)` is called after each batch when given.
    """
    texts = [chunk["text"] for chunk in chunks]
    parts = []
    for start in range(0, len(texts), batch_size):
        parts.append(embed_texts(texts[start:start + batch_size]))
        if progress:
            progress(min(start + batch_size, len(texts)), len(texts))

    if parts:
        vectors = np.vstack(parts)
        index = faiss.IndexFlatIP(vectors.shape[1])  # inner product == cosine (vectors are normalised)
        index.add(vectors)
    else:
        index = faiss.IndexFlatIP(EMBEDDING_DIM)
    return index


def search_many(stores, question, top_k=DEFAULT_TOP_K):
    """Search several (index, chunks) pairs and return the best chunks overall."""
    question_vector = embed_texts([question])
    results = []
    for index, chunks in stores:
        k = min(top_k, index.ntotal)
        if k <= 0:
            continue
        scores, ids = index.search(question_vector, k)
        for score, chunk_id in zip(scores[0], ids[0]):
            if chunk_id < 0:
                continue
            result = dict(chunks[chunk_id])
            result["score"] = float(score)
            results.append(result)
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]


def search(index, chunks, question, top_k=DEFAULT_TOP_K):
    """Find the chunks closest in meaning to the question (one document)."""
    return search_many([(index, chunks)], question, top_k)


def save_store(index, chunks, folder):
    """Save an index and its chunks to a folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # Serialising through Python avoids FAISS file-path problems with non-ASCII folders on Windows.
    (folder / "index.bin").write_bytes(faiss.serialize_index(index).tobytes())
    (folder / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")


def load_store(folder):
    """Load a saved index and chunk list. Returns (None, None) if missing."""
    folder = Path(folder)
    index_path = folder / "index.bin"
    chunks_path = folder / "chunks.json"
    if not (index_path.exists() and chunks_path.exists()):
        return None, None
    index = faiss.deserialize_index(np.frombuffer(index_path.read_bytes(), dtype="uint8"))
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    return index, chunks
