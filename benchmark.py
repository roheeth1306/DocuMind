"""Single-PDF, paired benchmark. Run with a local Ollama instance."""
import json
import statistics
from pathlib import Path
from time import perf_counter

import faiss
import requests

from document_processor import chunk_pages, extract_pages
from embedder import embed_texts
from llm import MODEL_NAME, OLLAMA_URL, build_prompt
from tests.test_rfc import CASES
from vector_store import build_index, search

PDF = Path("tests/fixtures/rfc9110.pdf")
METHODS = ["FAISS", "Hybrid", "Reranked"]
K = 5
REPEATS = 3


def generate(question, hits):
    response = requests.post(OLLAMA_URL, json={
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": build_prompt(question, hits)}],
        "stream": False, "think": False,
        "options": {"temperature": 0.2, "seed": 42},
    }, timeout=300)
    response.raise_for_status()
    return response.json()


def main():
    chunks = chunk_pages(extract_pages(str(PDF)), PDF.name)
    index = build_index(chunks)
    flat = faiss.IndexFlatIP(index.vectors.shape[1])
    flat.add(index.vectors)

    def retrieve(method, question):
        if method == "Reranked":
            return search(index, chunks, question, K, PDF.name, mode="always")
        query = embed_texts([question])
        if method == "FAISS":
            ids = flat.search(query, K)[1][0]
        else:
            ids = index.candidates(question, query[0], 20, PDF.name)[:K]
        return [chunks[i] for i in ids]

    print(len(chunks), "chunks. Warming up.", flush=True)
    for method in METHODS:
        hits = retrieve(method, "What is a user agent?")
    generate("What is a user agent?", hits)
    rows = []
    # Alternate questions to avoid reusing identical prompt prefixes.
    # Rotate methods so each runs first, second and third per question.
    with open("benchmark.jsonl", "w", encoding="utf8") as f:
        for rep in range(REPEATS):
            for slot in range(3):
                for i, (question, page) in enumerate(CASES):
                    method = METHODS[(i + slot + rep) % 3]
                    start = perf_counter()
                    hits = retrieve(method, question)
                    mid = perf_counter()
                    out = generate(question, hits)
                    end = perf_counter()
                    pages = [h["page"] for h in hits]
                    rank = pages.index(page) + 1 if page in pages else None
                    row = dict(method=method, trial=rep+1, question=question,
                               expected=page, pages=pages, rank=rank,
                               retrieval_ms=(mid-start)*1000, total_s=end-start,
                               answer=out["message"]["content"],
                               input_tokens=out.get("prompt_eval_count"),
                               output_tokens=out.get("eval_count"))
                    rows.append(row)
                    print(json.dumps(row), file=f, flush=True)
                    print(len(rows), method, page, rank, round(end-start, 2), flush=True)
    for method in METHODS:
        group = [r for r in rows if r["method"] == method]
        print(method, {key: statistics.mean(r[key] for r in group)
                       for key in ("retrieval_ms", "total_s")})


if __name__ == "__main__":
    main()
