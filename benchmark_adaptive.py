"""Run only the adaptive arm against the unchanged 100-question bank."""
import json
from time import perf_counter
from pathlib import Path
from benchmark100 import DOCS, ROOT
from benchmark import K, generate, build_index, chunk_pages, extract_pages, search


def run():
    old = {(r["doc"], r["id"]): r for r in
           map(json.loads, (ROOT / "reviewed.jsonl").read_text(encoding="utf8").splitlines())}
    assert len(old) == 100
    with (ROOT / "adaptive.jsonl").open("x", encoding="utf8") as f:
        for doc in DOCS:
            pdf = Path("tests/fixtures") / (doc + ".pdf")
            chunks = chunk_pages(extract_pages(str(pdf)), pdf.name)
            index = build_index(chunks)
            lines = (ROOT / (doc + ".txt")).read_text(encoding="utf-8-sig").splitlines()
            assert len(lines) == 20
            for mode in ("never", "always", "adaptive"):
                hits = search(index, chunks, "What is this document about?", K, pdf.name, mode=mode)
            generate("Give the topic in three words.", hits)
            used = 0
            for i, line in enumerate(lines, 1):
                p, key, q = line.split("|")
                prior = old[doc, i]
                assert (int(p), key, q) == (prior["page"], prior["reference"], prior["question"])
                trace = {}
                start = perf_counter()
                hits = search(index, chunks, q, K, pdf.name, trace=trace)
                mid = perf_counter()
                out = generate(q, hits)
                end = perf_counter()
                pages = [h["page"] for h in hits]
                row = dict(doc=doc, id=i, method="Adaptive", question=q, reference=key,
                           page=int(p), pages=pages, rank=pages.index(int(p))+1 if int(p) in pages else None,
                           retrieval_ms=(mid-start)*1000, total_s=end-start,
                           answer=out["message"]["content"], output_tokens=out.get("eval_count"), **trace)
                print(json.dumps(row), file=f, flush=True)
                used += trace["reranked"]
            print(doc, "reranked", used, "of 20", flush=True)
            index.client.close()


if __name__ == "__main__":
    run()
