# DocuMind 100-question evaluation

The five UTF-8 text files are the question bank. Each line gives a primary PDF page, the reference answer and the question separated by vertical bars. Page 0 identifies an intentionally absent fact. The accompanying text explains what is missing. Each document has 15 answerable and 5 unanswerable questions.

## Sources

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.pdf) covers a technical standard.
- [Attention Is All You Need](https://arxiv.org/pdf/1706.03762) covers a machine learning experiment.
- [United States Constitution](https://constitutioncenter.org/media/files/constitution.pdf) covers law and government.
- [Berkshire Hathaway 2023 shareholder letter](https://www.berkshirehathaway.com/letters/2023ltr.pdf) covers business and financial performance.
- [IPCC AR6 Synthesis Report, Summary for Policymakers](https://www.ipcc.ch/report/ar6/syr/downloads/report/IPCC_AR6_SYR_SPM.pdf) covers climate science.

The PDFs are in ../tests/fixtures. The HTTP questions differ from the earlier five-question pilot. Questions include direct lookup, paraphrases, dates, numerical facts, and questions about missing data. These hand-written cases favor short factual answers. Most missing facts are outside the document's date range or scope. They are relatively easy abstention cases.

## Protocol

Run from the project root using the same environment as benchmark.py with Ollama running. Use python benchmark100.py to run unfinished documents. To repeat from scratch, copy the project to a separate location and use a new bench100 folder containing just the five question files. Existing complete logs are skipped. Each run records a JSONL file per PDF. The reference answers and expected page are never sent to retrieval or generation.

Each document is indexed separately. FAISS uses exact inner product with the same normalized MiniLM vectors used by Qdrant. Hybrid uses dense plus BM25 with reciprocal rank fusion. Reranked adds the MiniLM cross-encoder over 20 fused candidates. The three methods use five passages, the same DocuMind prompt, Qwen 3.5 4B, temperature 0.2 and seed 42. Each question is asked once per method. Methods rotate through the first, second and third pass so no method always goes first.

Total time includes query embedding, search, optional reranking and local generation up to receipt of the complete answer. It excludes indexing, warm-up calls, model loading and UI rendering. Output length and local GPU load affect elapsed time. There is no repeated timing per question.

## Scoring

Review the requested fact against the key, accepting equivalent wording and units. A missing required part, wrong core fact or refusal on an answerable question fails. On a missing fact the model must decline to supply an unsupported answer. A relevant passage by itself earns no answer credit. This measures short-answer correctness, not the factuality of every supporting sentence or citation. Page hits measure the one designated PDF page, even when other pages also support the answer. The overall score weights all 100 questions equally. Each abstention is worth one point just like each correct factual answer.

The reviewed scores apply only to the saved run. Review any new answers before reusing the scoring file.

## Adaptive comparison

Run `python benchmark_adaptive.py` from the project root with the same local
Ollama model and five PDFs. The script requires the original reviewed.jsonl
and creates adaptive.jsonl exclusively. Use a separate copy of the project
without the adaptive output file for a fresh run. No original logs are
overwritten. The score thresholds are fixed for all questions and documents.
The script records the branch chosen, leading reciprocal rank fusion score,
cosine similarity, pages, timings and answer. The question key is checked
against the earlier run but is never used to choose a branch.

Open four-results.html for the comparison. Run
`python bench100/report.py --adaptive` to regenerate it after grading.
The report checks the log hashes, question keys and retrieved page order.
Identical answers inherit their earlier review. Answers differing from the
corresponding hybrid or reranked baseline are reviewed separately. The
adaptive.review.json changes map uses document name plus question number
as the key, with an empty string for correct and an error description for
incorrect. Never reuse the review for a different log.

The fourth run was timed separately on the same machine. Differences in
GPU load, prompt caching and answer length can affect the measured change.
The questions were already known during development. Use a held-out set
before treating the result as an estimate for new documents.
