"""Replay the frozen table subset with the current adaptive pipeline."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
from time import perf_counter

from benchmark import generate
from document_processor import extract_pages, chunk_pages
from vector_store import build_index, search


def main():
    cases = json.loads(Path("bench_formats/questions.json").read_text(encoding="utf8"))
    ids = {"projections": [1,2,4,5,10,14,16,17,19], "resnet": [2,6,9,18], "yolo": [2,6,12,19]}
    for name in ids:
        pdf = Path("tests/fixtures") / (name + ".pdf")
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != cases[name]["sha256"]:
            raise ValueError(f"Source differs from the frozen benchmark: {name}")
    output = Path("docs") / datetime.now().strftime("table-replay-%Y%m%d-%H%M%S.jsonl")
    print(f"Writing {output}")
    with output.open("x", encoding="utf8") as out:
        for name, numbers in ids.items():
            path = Path("tests/fixtures") / (name+".pdf")
            chunks = chunk_pages(extract_pages(path), path.name)
            index = build_index(chunks)
            for number in numbers:
                case = cases[name]["items"][number-1]
                q = case["question"]
                start = perf_counter()
                hits = search(index, chunks, q, 5)
                answer = generate(q, hits)["message"]["content"]
                record = dict(pdf=name, number=number, **case, answer=answer,
                              seconds=round(perf_counter()-start,3), pages=[h["page"] for h in hits])
                print(json.dumps(record), file=out, flush=True)
                print(name, number, ascii(answer[:95]), flush=True)


if __name__ == "__main__":
    main()
