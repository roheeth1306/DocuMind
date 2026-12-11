"""Central settings for DocuMind.

Every value can be overridden with an environment variable, for example:
    set DOCUMIND_MODEL=qwen3.5:4b        (Windows)
    export DOCUMIND_MODEL=qwen3.5:4b     (macOS / Linux)
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.environ.get("DOCUMIND_DATA", BASE_DIR / "data"))

# The server only ever listens on this computer.
HOST = "127.0.0.1"
PORT = int(os.environ.get("DOCUMIND_PORT", "8000"))

# Local language model (run `ollama list` to see the exact name of your model).
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODEL_NAME = os.environ.get("DOCUMIND_MODEL", "qwen3.5:4b")
MODEL_LABEL = os.environ.get("DOCUMIND_MODEL_LABEL", "Qwen 3.5 4B")
LLM_TIMEOUT_SECONDS = 300

# Embeddings
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Chunking
CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
MIN_CHUNK_CHARS = 50

# Retrieval
DEFAULT_TOP_K = 6
MAX_TOP_K = 20

# Limits
MAX_UPLOAD_MB = int(os.environ.get("DOCUMIND_MAX_UPLOAD_MB", "100"))
MAX_DOCUMENTS = 50
MAX_QUESTION_CHARS = 2000
MAX_SEARCH_MATCHES = 500
