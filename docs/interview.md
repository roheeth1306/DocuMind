# DocuMind interview guide

## A 30-second introduction

I built a local PDF assistant that answers questions and opens the original page for verification. I compared dense retrieval, hybrid search and two reranking strategies on the same questions. The most useful failure was a table lookup. The retriever found the correct page, but the parser split a year across columns. I used word positions to recover the headers and tested the same lookups again.

## Questions to practice

**1. Why combine BM25 with embeddings?**

BM25 rewards exact tokens such as a model number. Embeddings can connect a paraphrase to different wording. I use both because a question can contain both a precise identifier and a conceptual request.

**2. Why did you move from FAISS to Qdrant?**

FAISS was a useful exact dense baseline. Qdrant supports dense and sparse vectors, file filters and rank fusion in one embedded collection. The experiment changes retrieval methods too, so the accuracy difference cannot be attributed to the database alone.

**3. How does reciprocal rank fusion work?**

For zero-based rank r, each returning branch contributes 1 / (2 + r). First place in one and third in the other gives 0.5 + 0.25 = 0.75. This avoids directly adding raw lexical and cosine scores.

**4. When do you skip the cross-encoder?**

For a single PDF, when the leading fused result scores at least 0.75 and its cosine reaches 0.45. I always rerank across multiple documents. The thresholds are heuristics. I would tune them on a development set and check them on separate documents.

**5. What does reranking buy you?**

The cross-encoder sees the question and passage together. It can promote a more relevant candidate, but cannot recover a passage missing from the candidate pool or repair corrupted text.

**6. What did the last full benchmark show?**

Full reranking led with 86 correct answers out of 100 at a mean 2.429 seconds. Hybrid and adaptive both reached 84, at 2.064 and 2.165 seconds. Adaptive saved 264 ms versus full reranking while losing two correct answers. I would choose the policy based on latency and the cost of errors.

**7. How did you make the comparison fair?**

I held the PDF, question, prompt, five-passage budget, model and seed constant. Pipeline order rotated. Review used reference answers and hidden pipeline names. A single measurement per question leaves timing noise, and a two-answer gap needs more evidence before claiming superiority.

**8. How do you measure hallucinations?**

I included 25 missing-fact questions. All four methods declined all 25 on the format benchmark. I also track incorrect refusals on answerable cases. A separate audit would check each claim against its cited passage.

**9. How did you debug table errors?**

I checked the retrieved page, the serialized row and then the generated answer. A year had been split during conversion. I aligned original word positions with year columns, kept comparison labels and separated grouped rows. Adaptive went from 4 to 16 correct answers on 17 known table questions. The replay measures regression behavior. One two-period comparison still missed the prior value.

**10. What happens with a scan?**

A weak text layer triggers local OCR. I cap raster size and process pages in batches. OCR can confuse digits, so I preserve the page link and mark OCR evidence in the interface.

**11. Can a source score be treated as confidence?**

No. It measures cosine similarity between the question and passage. It cannot tell whether the generated claim follows from that passage.

**12. What would you change before a shared deployment?**

Add authentication, per-user storage and retrieval filters, resource limits and deletion controls. Isolate untrusted document content from instructions, test prompt injection and validate citations. Replace the in-memory rebuild with persistent indexing as the library grows.

## Live demonstration

Upload the projections report. Ask for the December median GDP growth for 2025. Check Table 1 on physical page 2, then ask for a stock closing price absent from the report. Explain how the answer, the passage and the PDF differ as forms of evidence.
