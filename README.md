<div align="center">

<img src="docs/banner.svg" width="100%" alt="DocuMind | Ask your PDFs. Check the evidence." />

**Chat with scanned reports, research papers and tables. Open the exact page behind an answer.**

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Qdrant](https://img.shields.io/badge/Qdrant-Hybrid_Search-9855e4?style=flat-square)](vector_store.py)
[![Ollama](https://img.shields.io/badge/Ollama-Qwen_3.5_4B-167a78?style=flat-square)](llm.py)
[![License](https://img.shields.io/badge/License-MIT-59647b?style=flat-square)](LICENSE)

[**Watch the demo**](#demo) &nbsp; · &nbsp; [**Quick start**](#quick-start) &nbsp; · &nbsp; [**Benchmarks**](#benchmarks) &nbsp; · &nbsp; [**Architecture**](docs/architecture.md)

</div>

## Demo

<a href="https://raw.githubusercontent.com/roheeth1306/DocuMind/main/docs/DocuMind.mp4"><img src="docs/walkthrough.gif" width="100%" alt="DocuMind indexes a Federal Reserve report, answers a GDP question, opens the source table on page 2 and declines a question about an unrelated stock price." /></a>

<div align="center">

[**▶ Open the full-resolution MP4**](https://raw.githubusercontent.com/roheeth1306/DocuMind/main/docs/DocuMind.mp4) &nbsp; · &nbsp; 41 seconds &nbsp; · &nbsp; Captioned, silent

</div>

> **What December median real GDP growth is projected for 2025?**
>
> **2.1%** · [Table 1, page 2](https://www.federalreserve.gov/monetarypolicy/files/fomcprojtabl20241218.pdf#page=2)
>
> The September row shows **2.0%** for the same year. Open the citation to check which forecast the answer uses.

## Inside DocuMind

| Capability | How it works |
| --- | --- |
| **Read difficult PDFs** | Layout analysis separates columns. Tesseract handles weak text layers. Table rows retain captions and grouped headers. |
| **Search across files** | Select one or more PDFs. Qdrant combines exact BM25 matches and MiniLM semantic matches using reciprocal rank fusion. |
| **Rerank selectively** | A cross-encoder reviews uncertain matches and multi-file results. Strong single-file matches skip this step. |
| **Verify answers** | Expand the retrieved passages or click a citation to open the original page. OCR and table labels identify how the evidence was extracted. |
| **Run locally** | The default setup uses embedded Qdrant and Ollama. After the models download, no external inference service is needed. |

## Quick start

Use Python 3.13 and Ollama. Start the Ollama desktop app or run `ollama serve` in another terminal. In PowerShell, run

```powershell
git clone https://github.com/roheeth1306/DocuMind.git
cd DocuMind
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3.5:4b
.\venv\Scripts\python.exe run.py
```

The browser opens at <http://127.0.0.1:8000>. Allow time for the initial embedding and reranking model downloads. The default configuration runs locally once the weights are cached. Keep the server on loopback. PDFs, passages and browser history contain readable document data.

Try the [Federal Reserve projections](https://www.federalreserve.gov/monetarypolicy/files/fomcprojtabl20241218.pdf). Click **Upload & index**, ask for the December median real GDP growth projection for 2025, and open physical page 2. Table 1 reports 2.1% in the current forecast and 2.0% in the September row.

> [!IMPORTANT]
> **Upgrading from the original GitHub release?** Keep your existing `data/library/` folder. This version uses a different index format. Re-upload the PDFs you want to search. The workspace currently supports clearing the whole library only. The original single-document deletion endpoint is unavailable.

## Benchmarks

**100 questions · 5 PDFs · 4 pipelines**

The same 75 answerable and 25 missing-fact questions went through each pipeline. All four declined all 25 missing-fact questions. Times include retrieval and generation with Qwen 3.5 4B and exclude indexing and warm-up.

| Method | Correct out of 100 | Mean response | Table lookups |
| --- | ---: | ---: | ---: |
| FAISS dense | 75 | 2.203 s | 4/17 |
| Qdrant hybrid | 84 | **2.064 s** | 6/17 |
| Hybrid with full reranking | **86** | 2.429 s | 4/17 |
| Hybrid with adaptive reranking | 84 | 2.165 s | 4/17 |

Full reranking led on accuracy. Hybrid search alone was fastest. Adaptive reranking skipped the cross-encoder on 55 queries and saved **264 ms** on average compared with full reranking. These timings are specific to this run.

### What changed after the benchmark?

The parser split some years and values across columns. Reconstructing the grid from PDF word positions and preserving table subheadings improved adaptive answers from **4/17 to 16/17** on the same table questions. One comparison still missed the prior forecast. This focused replay used known questions. The full benchmark above predates the fix.

[Benchmark methodology](bench_formats/README.md) · [Frozen questions](bench_formats/questions.json) · [Table replay](docs/table-results.md) · [Graded answers](bench_formats/reviewed.jsonl)

## Developer guide

[Architecture diagrams](docs/architecture.md) · [Design tradeoffs and interview questions](docs/interview.md) · [MIT license](LICENSE)

<details>
<summary><strong>Retrieval and adaptive routing</strong></summary>

PyMuPDF extracts page-linked passages. Embedded Qdrant runs in memory without
a separate service. Each selected PDF has two filtered search branches.

- Normalized all-MiniLM-L6-v2 embeddings retrieve passages by cosine similarity.
- BM25 uses case-folded word tokens, k1=1.2 and b=0.75. Qdrant supplies IDF
  across the library. A query without known terms uses dense retrieval alone.

Qdrant combines the top 20 from each branch with reciprocal rank fusion.
Single-PDF retrieval uses adaptive reranking. It keeps the fused order when
the top passage has RRF >= 0.75 and cosine similarity >= 0.45. With Qdrant's
default rank constant of 2, this requires first place in one search and top
three in the other. These thresholds are heuristics, not probabilities.
Otherwise cross-encoder/ms-marco-MiniLM-L-6-v2 reranks the fused candidates.
The API always reranks when combining multiple selected PDFs to keep scores
comparable across documents. The UI still displays cosine similarity.

Use search(..., mode="always") for full reranking, mode="never" for hybrid
alone, or the default mode="adaptive". Pass trace={} to capture the routing
decision and scores for nonempty searches. The original benchmark scripts
explicitly use full reranking to preserve their baselines.

The first run downloads missing model weights from Hugging Face. After that,
retrieval runs offline. Existing chunks.json libraries migrate automatically.
The old index.faiss is ignored. Startup reconstructs the Qdrant collection
from saved passages and cached embeddings. Uploads reuse existing embeddings
and rebuild BM25 statistics. This approach is intended for small local libraries.

</details>

<details>
<summary><strong>Configuration, privacy and OCR</strong></summary>

Use DOCUMIND_DATA_DIR to isolate a library, DOCUMIND_PORT to change the web port, and DOCUMIND_MODEL and DOCUMIND_MODEL_LABEL to select another installed model. OLLAMA_BASE_URL controls the generation endpoint. A remote endpoint receives the question and retrieved text.

- The chat fills the workspace. Click **View document** (or double-click a PDF in
  the sidebar) to open the viewer as a drawer; it is closed by default.
- Tick several PDFs in the sidebar to ask one question across all of them. The
  server retrieves passages from each selected document and merges them by score.
- Clicking a source chip in an answer opens that PDF in the viewer at the cited page.
- Chat history is saved in this browser's `localStorage`, separately for each
  combination of selected documents.
- Uploaded PDFs are copied into `data/documents/` for preview.
- “Clear all documents” removes the index, chunks, manifest, and preview copies,
  but never touches PDFs outside the app.
- If Ollama is offline, the UI shows an offline status and a readable error with
  a retry action instead of a fabricated answer.
- The local parser reads multi-column pages and tables with PyMuPDF4LLM.
  Short, fragmented or corrupt text layers trigger offline Tesseract OCR at up
  to 220 dpi. English data is bundled in tessdata/ under the accompanying
  Apache 2.0 license. Set DOCUMIND_TESSDATA and DOCUMIND_OCR_LANG to use
  other installed traineddata files. Scans are slower to import. Check
  complex tables and low-quality scans against the original PDF.
- On the first server startup after upgrading, saved PDFs are reprocessed
  once. Missing originals retain their saved passages. Existing page
  citations continue to use physical PDF page numbers.

</details>

<details>
<summary><strong>Tests and benchmark reproduction</strong></summary>

Run from the activated virtual environment.

```powershell
python -m unittest tests.test_parser tests.test_adaptive
python -m tests.test_migration
```

For the table replay, save the [three source PDFs](bench_formats/sources.json) under `tests/fixtures/` as `projections.pdf`, `resnet.pdf` and `yolo.pdf`. Install the benchmark dependency with `python -m pip install faiss-cpu==1.16.1` and run `python benchmark_tables.py` with Ollama running. The runner verifies the PDF hashes and writes a new timestamped file under `docs/`.

</details>

<details>
<summary><strong>Project layout</strong></summary>

```text
server.py                  Local Starlette API + static file server
run.py                     One-command launcher
static/
  index.html               Workspace shell
  css/styles.css           Dark visual system and responsive layout
  js/api.js                Backend requests and upload progress
  js/store.js              Local preferences and chat history
  js/components.js         Reusable UI components and safe markdown
  js/app.js                Application controller
data/
  embeddings.npz           Local dense vector cache
  chunks.json              Indexed text chunks
  documents.json           Local document manifest
  documents/               Preview copies of uploaded PDFs
```

</details>

<details>
<summary><strong>Recreate the walkthrough</strong></summary>

The [41-second walkthrough](docs/DocuMind.mp4) uses captioned screenshots captured from a running app with a temporary library. Waiting periods are compressed. To regenerate it on Windows with Microsoft Edge and the local model running, put the public report in `tests/fixtures/projections.pdf` and run the following in the activated environment. The script replaces the MP4.

```powershell
python -m pip install playwright imageio-ffmpeg pillow
python record_demo.py
```

</details>
