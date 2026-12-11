<div align="center">

# 🧠 DocuMind

### Your documents. Your questions. Your machine.

**A private, local AI document assistant that reads your PDFs, answers with page-cited sources, and never sends a single word to the cloud.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Runs locally](https://img.shields.io/badge/100%25-local-8B5CF6)](https://ollama.com)
[![No API key needed](https://img.shields.io/badge/no%20API%20key-22D3EE)](#quick-start)

<img src="docs/screenshot.png" alt="DocuMind chat-first workspace" width="900">

</div>

---

## ✨ Why DocuMind?

Most "chat with your PDF" tools upload your file to a server. DocuMind doesn't. The PDF, the embeddings, the search index and the language model all live on **your** computer.

| | DocuMind | Typical cloud tool |
|---|---|---|
| Where documents go | Stay on your disk | Uploaded to a server |
| Model | Ollama · Qwen 3.5 4B | Paid API |
| Internet needed after setup | ❌ No | ✅ Yes |
| Source citations | Click a source → jump to that PDF page | Usually plain text |
| Multi-document questions | ✅ Tick several PDFs, ask once | Often one file at a time |

### Highlights

- 💬 **Chat with one PDF or many** — select several documents in the sidebar and ask a single question across all of them.
- 📌 **Grounded answers with clickable citations** — every answer points to the exact page; clicking a source opens the PDF at that page.
- 📄 **Distraction-free reader** — the chat fills the workspace. Hit **View document** to slide the PDF open only when you need it.
- 🔍 **Document search with highlights**, page navigation, zoom, fit and full screen.
- 🧠 **Sentence-aware chunking** — smarter chunks, better retrieval (see below).
- 🚫 **It refuses to guess** — if the answer isn't in the documents, it says so.
- 💾 **Persistent library & chat history** — documents are indexed once; conversations are saved in your browser.
- 🔒 **Private by design** — the server binds to `127.0.0.1` and rejects cross-site requests.

---

## 🧩 The chunking detail: sentence-aware, not fixed-size

Naive splitters cut text every N characters. That breaks sentences in half, separates a claim from its qualifier, and causes what we call the **"S decrease"** — the drop in semantic quality and continuity that makes retrieval worse and answers vaguer.

DocuMind does it differently in [`document_processor.py`](document_processor.py):

1. Extract text **page by page** with PyMuPDF.
2. Split **only at sentence boundaries** (`[.!?]` or blank lines), never mid-sentence.
3. Pack whole sentences into ~800-character chunks.
4. Carry a **150-character overlap** forward, snapped to a whole word, so context survives the boundary.
5. Store the filename and page number with every chunk, so any answer can be cited.

Every chunk therefore contains complete thoughts. In our evaluation this beat fixed-size chunking on both retrieval accuracy and answer quality — including on an 86-page finance textbook.

```mermaid
flowchart LR
    A[PDF upload] --> B[Text per page<br/>PyMuPDF]
    B --> C[Sentence-aware chunks<br/>+ overlap, page tags]
    C --> D[Embeddings<br/>all-MiniLM-L6-v2]
    D --> E[(FAISS index<br/>per document)]
    Q[Your question] --> F[Embed question]
    F --> G[Search selected documents]
    E --> G
    G --> H[Top passages + page numbers]
    H --> I[Local LLM via Ollama]
    I --> J[Answer + clickable sources]
```

---

## 🚀 Quick start

**You need:** Python 3.10+, [Ollama](https://ollama.com), and roughly 6 GB of free RAM.

### 1 · Install the local model

```bash
ollama pull qwen3.5:4b
```

### 2 · Start DocuMind

**Windows** — double-click `start.bat`. It creates the virtual environment, installs dependencies and opens the app.

**macOS / Linux**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python server.py
```

### 3 · Open the app

Visit **<http://127.0.0.1:8000>**. Upload a PDF (a fictional sample report is in `sample_docs/`), tick the documents you want, and ask away.

> The first launch downloads the embedding model (~90 MB). After that, DocuMind works offline.

---

## 🎮 Using the workspace

1. **Select** one or more PDFs with the checkboxes in the sidebar.
2. **Ask** a question in the big chat panel. Answers stream in with source chips like `[1] p.4`.
3. **Click a source** to open that PDF in the drawer at the cited page. Use the chips at the top of the drawer to switch documents.
4. **View a document** any time with the **View document** button, or double-click it in the sidebar.
5. **Copy**, **regenerate**, or browse **Chat History** — every selection of documents gets its own conversation.
6. **Settings** lets you tune the number of sources, test the Ollama connection, and clear history or the library.

---

## ⚙️ Configuration

Set environment variables, or edit [`config.py`](config.py) directly.

| Variable | Default | Meaning |
|---|---|---|
| `DOCUMIND_MODEL` | `qwen3.5:4b` | Ollama model name |
| `DOCUMIND_MODEL_LABEL` | `Qwen 3.5 4B` | Name shown in the interface |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Where Ollama is running |
| `DOCUMIND_PORT` | `8000` | Port for the web app |
| `DOCUMIND_DATA` | `./data` | Where PDFs and indexes are stored |
| `DOCUMIND_MAX_UPLOAD_MB` | `100` | Largest PDF accepted |

Chunk size, overlap, retrieval depth and other limits live in `config.py`:

```python
CHUNK_SIZE = 800        # characters per chunk
CHUNK_OVERLAP = 150     # overlapping tail, snapped to a word
DEFAULT_TOP_K = 6       # passages pulled per answer
```

---

## 📊 Evaluation

`eval.py` runs 19 questions against the sample report, covering rephrased wording, a calculation, and near-miss traps whose answers are deliberately absent.

| Metric | Result |
|---|---|
| Right page retrieved | **14 / 14** |
| Correct answers | **14 / 14** |
| Correct refusals | **5 / 5** |

The same harness was used to compare fixed-size and **sentence-aware** chunking, and to test an 86-page finance textbook. Run it yourself with `python eval.py` (Ollama must be running).

---

## 🗂 Project structure

```text
server.py              FastAPI app: serves the UI and the API
library.py             Stores PDFs, chunks and per-document FAISS indexes
document_processor.py  PDF text extraction + sentence-aware chunking
embedder.py            Local embeddings (sentence-transformers)
vector_store.py        FAISS search across one or many documents
llm.py                 Prompt building + the Ollama client
config.py              Settings
eval.py                Automatic accuracy test
static/                Front end (HTML, CSS, JavaScript — no build step)
sample_docs/           A fictional annual report for testing
data/                  Indexes and PDF copies (git-ignored)
docs/screenshot.png    Workspace preview
```

### API

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Server, Ollama and model status |
| `GET` / `DELETE` | `/api/documents` | List or clear the library |
| `DELETE` | `/api/documents/{id}` | Remove one document |
| `POST` | `/api/documents/upload` | Upload a PDF (indexed in the background) |
| `GET` | `/api/jobs/{id}` | Indexing progress |
| `GET` | `/api/documents/{id}/page/{n}` | Rendered page image (zoom, highlights) |
| `GET` | `/api/documents/{id}/search` | Find text inside a document |
| `POST` | `/api/chat` | Ask a question over selected documents |

---

## 🔐 Privacy & security

- The server listens on `127.0.0.1` only and rejects cross-site requests.
- Uploads are validated (PDF header, size limit) and stored under `data/`, which is git-ignored.
- Documents are identified by a hash of their content, so the same PDF is never indexed twice.
- Chat history lives in your browser's local storage — not on the server, never in the cloud.

---

## ⚠️ Limitations

- Scanned PDFs are not supported yet (no OCR).
- Tables are read as plain text, so numbers in complex tables can be unreliable.
- A 4B model can still make mistakes — always check the cited page for important facts.

## 🛣 Roadmap

- [ ] OCR for scanned PDFs
- [ ] Hybrid search (keyword + semantic) and re-ranking
- [ ] Better table extraction
- [ ] Streaming answers

---

## 📄 License

MIT — see [LICENSE](LICENSE).

<p align="center"><sub>Built with PyMuPDF · sentence-transformers · FAISS · Ollama · FastAPI. No paid APIs, no data leaving your machine.</sub></p>
