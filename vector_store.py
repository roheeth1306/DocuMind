"""Local Qdrant hybrid retrieval. Published indexes are immutable snapshots."""
import hashlib
import json
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import numpy as np
from qdrant_client import QdrantClient, models
from sentence_transformers import CrossEncoder

from embedder import embed_texts, MODEL_NAME

COLLECTION = "passages"
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
CACHE = "embeddings.npz"


@lru_cache(maxsize=1)
def get_reranker():
    try:
        return CrossEncoder(RERANKER, local_files_only=True)
    except OSError:
        return CrossEncoder(RERANKER)


def tokens(text):
    return re.findall(r"\w+", text.casefold())


class HybridIndex:
    def __init__(self, chunks, vectors):
        self.vectors = vectors
        self.client = QdrantClient(":memory:")
        self.client.create_collection(
            COLLECTION,
            vectors_config={"dense": models.VectorParams(
                size=vectors.shape[1], distance=models.Distance.COSINE)},
            sparse_vectors_config={"bm25": models.SparseVectorParams(
                modifier=models.Modifier.IDF)},
        )
        counts = [Counter(tokens(c["text"])) for c in chunks]
        avg_len = sum(c.total() for c in counts) / len(counts) or 1
        self.vocab = {}
        points = []
        for i, terms in enumerate(counts):
            # BM25 document-side TF saturation and length normalization.
            # Qdrant applies corpus IDF to the query at search time.
            k1, b = 1.2, 0.75
            norm = k1 * (1 - b + b * terms.total() / avg_len)
            vector = {"dense": vectors[i].tolist()}
            if terms:
                vector["bm25"] = models.SparseVector(
                    indices=[self.vocab.setdefault(t, len(self.vocab)) for t in terms],
                    values=[tf * (k1 + 1) / (tf + norm) for tf in terms.values()],
                )
            points.append(models.PointStruct(
                id=i, vector=vector, payload={"source": chunks[i]["source"]}))
        self.client.upsert(COLLECTION, points)

    def candidates(self, question, dense, limit, source):
        return [hit.id for hit in self.fused(question, dense, limit, source)]

    def fused(self, question, dense, limit, source):
        scope = None
        if source is not None:
            scope = models.Filter(must=[models.FieldCondition(
                key="source", match=models.MatchValue(value=source))])
        branches = [models.Prefetch(query=dense.tolist(), using="dense",
                                    filter=scope, limit=limit)]
        ids = sorted({self.vocab[t] for t in tokens(question) if t in self.vocab})
        if ids:
            sparse = models.SparseVector(indices=ids, values=[1.0] * len(ids))
            branches.append(models.Prefetch(query=sparse, using="bm25",
                                            filter=scope, limit=limit))
        hits = self.client.query_points(
            COLLECTION, prefetch=branches, query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit, with_payload=False,
        ).points
        return hits


def add_to_index(index, chunks, batch_size=32, progress=None, *, existing=()):
    if not chunks:
        return index
    # Recalculate BM25 lengths for the enlarged corpus, reusing old embeddings.
    matrices = [] if index is None else [index.vectors]
    if len(existing) != (len(index.vectors) if index is not None else 0):
        raise ValueError("Existing chunks must match the current index.")
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        matrices.append(embed_texts([c["text"] for c in batch]))
        if progress:
            progress(start + len(batch), len(chunks))
    return HybridIndex([*existing, *chunks], np.vstack(matrices))


def build_index(chunks):
    return add_to_index(None, chunks)


def needs_reranking(rrf, cosine):
    """Qdrant default RRF gives 1/2 for rank one, 1/3 for rank two.

    A score of at least 0.75 requires first place in one branch and
    top three in the other. Also require a meaningful semantic match.
    """
    return rrf < 0.75 or cosine < 0.45


def search(index, chunks, question, top_k=6, source=None, *, mode="adaptive", trace=None):
    if mode not in ("adaptive", "always", "never"):
        raise ValueError("Expected adaptive, always or never")
    if index is None or not chunks or not question.strip() or top_k < 1:
        return []
    dense = embed_texts([question])[0]
    hits = index.fused(question, dense, max(20, top_k), source)
    if not hits:
        return []
    ids = [hit.id for hit in hits]
    cosine = float(index.vectors[ids[0]] @ dense)
    rerank = mode == "always" or (
        mode == "adaptive" and needs_reranking(hits[0].score, cosine)
    )
    if trace is not None:
        trace.update(reranked=rerank, rrf=float(hits[0].score), cosine=cosine)
    if not rerank:
        return [dict(chunks[i], score=float(index.vectors[i] @ dense))
                for i in ids[:top_k]]
    pairs = [(question, chunks[i]["text"]) for i in ids]
    scores = get_reranker().predict(pairs, batch_size=8, show_progress_bar=False)
    ranked = sorted(zip(ids, scores), key=lambda pair: pair[1], reverse=True)
    # Preserve the cosine similarity displayed by the existing source cards.
    return [dict(chunks[i], score=float(index.vectors[i] @ dense),
                 rerank_score=float(score)) for i, score in ranked[:top_k]]


def fingerprint(chunks):
    raw = json.dumps([MODEL_NAME, chunks], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def atomic_write(path, writer):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        with name.open("wb") as f:
            writer(f)
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def cache_vectors(folder, index, chunks):
    atomic_write(folder / CACHE, lambda f: np.savez(
        f, vectors=index.vectors, fingerprint=fingerprint(chunks)))


def save_store(index, chunks, folder="data"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cache_vectors(folder, index, chunks)
    raw = json.dumps(chunks, ensure_ascii=False).encode()
    atomic_write(folder / "chunks.json", lambda f: f.write(raw))


def load_store(folder="data"):
    folder = Path(folder)
    path = folder / "chunks.json"
    if not path.exists():
        return None, None
    chunks = json.loads(path.read_text(encoding="utf-8"))
    if not chunks:
        return None, None
    # Old FAISS libraries already contain all necessary text in chunks.json.
    try:
        with np.load(folder / CACHE, allow_pickle=False) as cache:
            if cache["fingerprint"].item() == fingerprint(chunks):
                vectors = cache["vectors"]
                if vectors.shape == (len(chunks), 384) and np.isfinite(vectors).all():
                    return HybridIndex(chunks, vectors), chunks
    except (OSError, ValueError, KeyError, EOFError, BadZipFile):
        pass
    index = build_index(chunks)
    cache_vectors(folder, index, chunks)
    return index, chunks
