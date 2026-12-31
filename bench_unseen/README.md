# Four-pipeline evaluation on new documents

Open [the interactive results](results.html) or inspect [the scored answers](reviewed.jsonl). The original DocuMind app and its library are independent of this directory.

## Design

Five new public PDFs contain 389 pages in total. Each PDF has 15 answerable questions and five questions about absent facts. The reference page is the 1-based physical PDF page, which can differ from the page printed in the document. Each question uses one selected PDF. This is a test of new prompts and documents within DocuMind. It does not establish whether Qwen encountered the source material during training.

The [frozen question bank](questions.json) includes URLs, PDF checksums, primary evidence pages, and keys. Its SHA-256 digest is fcef235aaadf4984ffbd2336d930b23109678d89b7b20ea40b1a4a69d745416b. The runner checks for identical questions in the prior 100-question set. No answers from those earlier runs enter this comparison.

PDFs were downloaded from [arXiv](https://arxiv.org/pdf/1810.04805), the [Federal Reserve](https://www.federalreserve.gov/monetarypolicy/files/20240705_mprfullreport.pdf), [NASA](https://science.nasa.gov/wp-content/uploads/2023/09/Apollo_11.pdf), [GovInfo](https://www.govinfo.gov/content/pkg/GOVMAN-2022-12-31/pdf/GOVMAN-2022-12-31-Declaration-of-Independence-2.pdf), and the [RFC Editor](https://www.rfc-editor.org/rfc/rfc9111.pdf). The press kit is a scan with broken word spacing in its text layer. It was processed with the ordinary chunker and no special cleanup.

## Execution

Run python benchmark_unseen.py from the root in an isolated copy with the project dependencies, faiss-cpu, and Qwen 3.5 4B available in Ollama. The script exclusively creates one JSONL file per PDF and refuses to overwrite existing logs. Use a clean output directory containing the five text files, sources.json and questions.json for a new run. Keep the original graded run separate.

All four methods share identical MiniLM embeddings and chunks. FAISS uses exact inner product. Hybrid fuses dense and BM25 ranks in Qdrant. Full reranking scores up to 20 fused candidates with a MiniLM cross-encoder. Adaptive reranking skips the cross-encoder when top RRF is at least 0.75 and cosine at least 0.45. The thresholds were unchanged. Each route sends five passages to the same generation function, temperature 0.2 and seed 42.

After warm-up, four passes per PDF rotate the method assigned to each question. Each pass includes five requests per method. Identical questions are spaced 20 calls apart to limit prompt reuse. Calls are sequential on one local GPU to avoid resource contention. Each method answers each question once. Time runs from embedding through the complete Ollama response and excludes indexing, warm-up and UI rendering. Generated answer lengths affect the results.

## Grading

Use python bench_unseen/review.py bert to inspect responses without labels, or add question numbers to read full answers. Identical answers to the same question share a review key. The score gives one point for the requested fact with correct units, accepting equivalent phrasing. A refusal on an answerable item or a wrong or missing required part receives zero. For missing facts the response must avoid supplying an unsupported answer. The score does not certify every extra detail or citation. Page hit rates use only the 75 answerable items and one designated evidence page, even if another page supports the answer.

The review files bind incorrect response IDs and notes to the raw log hashes. New outputs need independent review. Run python bench_unseen/report.py to validate the four-way pairing and rebuild the HTML and JSONL from a graded run. The results are descriptive for these documents. Small timing differences and single-question accuracy gaps may change on another run.

## Review notes

The 80 outputs per document were grouped by question and distinct answer text. Method names were hidden in the review view. I inspected requested facts, checking longer outputs where an initial response and the conclusion could differ. For the Apollo crew question, I credited an explicit final identification of Michael Collins despite conflicting earlier text. This is a requested-fact grade, not a pass for the whole response. Truncated output with no clear correct conclusion failed. All measured times, including unusually long generations, are retained.

Apollo item 14 asks about an optional delay. Page 16 describes a planned 12-hour option. Page 75 also discusses a contingency delay of one or more revolutions. The key uses the planned option. All four answers gave the contingency instead. Accepting both interpretations would add one point to every overall score and leave the differences unchanged.
