"""Turn text into embeddings (lists of numbers) with a small local model."""

import threading

import numpy as np

from config import EMBEDDING_DIM, EMBEDDING_MODEL

_model = None
_load_lock = threading.Lock()
_encode_lock = threading.Lock()


def get_model():
    """Load the embedding model once, the first time it is needed."""
    global _model
    if _model is None:
        with _load_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def embed_texts(texts):
    """Return a float32 array with one normalised vector per text."""
    if not texts:
        return np.zeros((0, EMBEDDING_DIM), dtype="float32")
    model = get_model()
    with _encode_lock:
        vectors = model.encode(
            list(texts),
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
    return np.array(vectors, dtype="float32")
