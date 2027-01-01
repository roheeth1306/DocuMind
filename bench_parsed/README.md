# DocuMind parser comparison

The [report](results.html) compares 400 new responses with [the earlier run](../bench_unseen/results.html). Each answer card expands to show the previous response, retrieved pages, time and grade. The filter for changed correctness isolates gains and regressions. The [new scored log](reviewed.jsonl) and [baseline](../bench_unseen/reviewed.jsonl) can be joined on doc, id and method.

## What changed

Extraction uses PyMuPDF4LLM layout analysis, local Tesseract OCR for missing or damaged text, and row-wise table serialization with repeated column labels. The chunker retains short text, limits oversized runs, and keeps table rows separate from prose. The PDFs, physical page IDs, [100 questions and reference answers](../bench_unseen/questions.json), passage limit, models, seed, route thresholds and run order are unchanged. The four pipelines are interleaved on the same machine. The previous run was recorded separately. These results measure the combined parser and chunking change. They cannot establish how much each individual feature contributed.

The reported preparation time includes extraction, OCR, layout and chunking. Index time includes embedding, Qdrant and FAISS index construction. Both are separate from warm query latency. The parser records the page numbers where OCR output was used and counts detected table regions. Counts are not an audit of cell accuracy. Complicated headers, multi-page tables, handwriting and marginal notes may still parse poorly. This English OCR model was downloaded from [Tesseract tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast).

## Review and reproduction

From the DocuMind root, run python benchmark_parsed.py with the project dependencies, faiss-cpu and local Ollama running. Use a fresh copy of bench_parsed without raw JSONL logs for a new evaluation. The runner verifies the bank and original PDF hashes. Existing raw answer logs are protected by exclusive creation. The previous run's original ingestion times were not logged.

Scoring follows the [prior rubric](../bench_unseen/README.md). Each correct requested fact or appropriate abstention earns one point. The score is not a guarantee that supporting sentences or citations are accurate. Question 54 keeps its original answer key for the planned delay. One other contingency is also described in the source. The 75 page-based scores use a single reference page even when an answer appears elsewhere.

Run python bench_parsed/review.py apollo to inspect distinct responses without method labels. Supply question numbers as additional arguments for full answers. Exact previously correct responses to the same question are omitted from the short review view. Review changed answers and use review.sign to bind error notes to the new log digest. Run python bench_parsed/report.py to validate the pairing, routing and per-method pass counts and create the interactive report.
