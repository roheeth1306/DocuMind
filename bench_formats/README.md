# DocuMind format benchmark

[Interactive report](results.html) | [Frozen prompts and reference answers](questions.json) | [Graded output](reviewed.jsonl)

The five PDFs have 205 physical pages. Each document supplies 15 answerable questions and five that require a fact missing from that document. The questions and PDF hashes were frozen before the first query. All 100 questions are distinct from the previous 200 DocuMind prompts. The model may have encountered public material during training. This is a new DocuMind evaluation set, not a guarantee of model-level novelty.

## Documents

- [Deep Residual Learning for Image Recognition](https://arxiv.org/pdf/1512.03385) and [You Only Look Once](https://arxiv.org/pdf/1506.02640) are two-column research papers with comparative results tables.
- The [December 2024 Summary of Economic Projections](https://www.federalreserve.gov/monetarypolicy/files/fomcprojtabl20241218.pdf) includes grouped year columns, different summary statistics, prior forecast rows and error ranges.
- The [Apollo 8 press kit](https://science.nasa.gov/wp-content/uploads/2023/09/Apollo_08.pdf) and [1935 Social Security Act](https://www.govinfo.gov/content/pkg/STATUTE-49/pdf/STATUTE-49-Pg620.pdf) are digitized historical documents with embedded page images and text layers. The law questions refer only to the original text. Some embedded font objects trigger MuPDF warnings. The parser uses the ordinary OCR rule without special cleanup.

## Method

The four pipelines run in rotation through the same 100 questions, one PDF selected at a time. Each occupies every pass position 25 times and gets one timed answer per question. They share passages, five chunks of context, normalized MiniLM embeddings, the DocuMind prompt, Qwen 3.5 4B, seed 42 and temperature 0.2. FAISS uses exact inner-product search. Qdrant hybrid uses BM25 and dense search with reciprocal rank fusion. Full reranking uses a MiniLM cross-encoder on up to 20 fused passages. Adaptive skips reranking when the leading RRF is at least 0.75 and cosine is at least 0.45. No production settings were tuned on this set.

Total latency runs from query embedding through the complete answer. One-time import, warm-up and UI rendering are excluded. Response length and GPU load affect timings. The 95th percentile is the 95th sorted time of 100. No time outliers are removed.

## Review

The review view groups identical responses and hides pipeline names. The answer key requires the requested facts including units, row, column, year and every part of a multi-part question. Equivalent formatting and rounding that preserves the requested precision are accepted. A false answer, missing required part, ambiguous unresolved answer or refusal on an answerable item scores zero. A missing fact requires an explicit abstention without inventing the requested value. A correct final answer earns credit even when ancillary details need checking. This score is not a citation or full factuality audit.

Page hit rates use one designated physical PDF page per answerable question. A hit does not establish that the correct table cell or passage was recovered. Table lookup IDs within each file were set before grading: ResNet 2, 6, 9, 18; YOLO 2, 6, 12, 19; projections 1, 2, 4, 5, 10, 14, 16, 17, 19. Missing facts are excluded from all evidence categories.

## Reproduction

Use the existing Python environment, faiss-cpu, and local Ollama. From the project root run python benchmark_formats.py in a copy with no answer logs under bench_formats. Keep the question files, sources.json, questions.json, PDFs, original two question banks and saved baseline reviews. Existing JSONL files are protected by exclusive creation. Review new responses independently with python bench_formats/review.py resnet, adding local question IDs for full text. The review.sign function associates error notes with a digest of each raw log. Run python bench_formats/report.py to check pairing, routing, balance and hashes and regenerate the report.
