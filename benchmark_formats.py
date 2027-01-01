"""New formats benchmark using the unmodified interleaved DocuMind runner."""
import hashlib
import json
from pathlib import Path
import pymupdf

ROOT = Path("bench_formats")


def freeze():
    prior = set()
    for name in ("bench100", "bench_unseen"):
        prior.update(r["question"].casefold() for r in map(json.loads, (Path(name)/"reviewed.jsonl").read_text().splitlines()))
    cases = {}
    seen = set()
    for doc,url in json.loads((ROOT/"sources.json").read_text()).items():
        pdf = Path("tests/fixtures") / (doc+".pdf")
        items = []
        with pymupdf.open(pdf) as source:
            for line in (ROOT/(doc+".txt")).read_text(encoding="utf-8-sig").splitlines():
                p,ref,q = line.split("|")
                assert 0 <= int(p) <= len(source)
                assert q.casefold() not in seen | prior
                seen.add(q.casefold())
                items.append(dict(page=int(p),reference=ref,question=q))
        assert len(items)==20 and sum(not t["page"] for t in items)==5
        cases[doc] = dict(pdf=str(pdf),url=url,sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),items=items)
    assert len(seen)==100
    snapshot = json.dumps(cases,indent=2).encode()
    lock = ROOT/"questions.json"
    if lock.exists():
        assert snapshot == lock.read_bytes()
    else:
        lock.write_bytes(snapshot)
    print("Question bank SHA256",hashlib.sha256(snapshot).hexdigest(),flush=True)
    return cases


if __name__=="__main__":
    from benchmark_unseen import run
    for number,(doc,entry) in enumerate(freeze().items()):
        run(doc,entry,number,output=ROOT)
