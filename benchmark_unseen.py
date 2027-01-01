"""Prospective four-way evaluation. Run from the DocuMind root."""
import hashlib
import json
from pathlib import Path
from time import perf_counter
import faiss
from benchmark import K, generate, build_index, chunk_pages, extract_pages, embed_texts, search

ROOT = Path('bench_unseen')
METHODS = ['FAISS','Hybrid','Reranked','Adaptive']
MODES = {'Hybrid':'never','Reranked':'always','Adaptive':'adaptive'}


def freeze():
    old = {r['question'] for r in map(json.loads,Path('bench100/reviewed.jsonl').read_text().splitlines())}
    cases = {}
    seen = set()
    for doc,url in json.loads((ROOT/'sources.json').read_text()).items():
        pdf = Path('tests/fixtures')/(doc+'.pdf')
        items = []
        for line in (ROOT/(doc+'.txt')).read_text(encoding='utf-8-sig').splitlines():
            p,ref,q = line.split('|')
            assert q not in seen and q not in old
            seen.add(q)
            items.append(dict(page=int(p),reference=ref,question=q))
        assert len(items)==20 and sum(not t['page'] for t in items)==5
        cases[doc] = dict(pdf=str(pdf),url=url,sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),items=items)
    assert len(seen)==100
    snapshot = json.dumps(cases,indent=2).encode()
    lock = ROOT/'questions.json'
    if lock.exists():
        assert snapshot == lock.read_bytes()
    else:
        lock.write_bytes(snapshot)
    print('Question bank SHA256',hashlib.sha256(snapshot).hexdigest(),flush=True)
    return cases


def run(doc, entry, number, output=ROOT):
    pdf = Path(entry['pdf'])
    start = perf_counter()
    pages = extract_pages(str(pdf))
    chunks = chunk_pages(pages,pdf.name)
    parsed = perf_counter()
    index = build_index(chunks)
    flat = faiss.IndexFlatIP(index.vectors.shape[1])
    flat.add(index.vectors)
    stats = dict(extraction_s=parsed-start, indexing_s=perf_counter()-parsed,
                 pages=len(pages), chunks=len(chunks),
                 ocr=[p["page"] for p in pages if p.get("ocr")],
                 tables=sum(p.get("tables",0) for p in pages))
    (output/(doc+'.stats.json')).write_text(json.dumps(stats,indent=2))
    print('OCR pages',len(stats['ocr']),'tables',stats['tables'],flush=True)

    def retrieve(method, q, trace):
        if method == 'FAISS':
            ids = flat.search(embed_texts([q]),K)[1][0]
            return [chunks[i] for i in ids]
        return search(index,chunks,q,K,pdf.name,mode=MODES[method],trace=trace)

    for m in METHODS:
        hits = retrieve(m,'What is this document about?',{})
    generate('Give the topic in three words.',hits)
    print(doc,len(chunks),'chunks',flush=True)
    with (output/(doc+'.jsonl')).open('x',encoding='utf8') as log:
        for slot in range(4):
            for i,case in enumerate(entry['items']):
                method = METHODS[(i+slot+number)%4]
                q = case['question']
                trace = {}
                start = perf_counter()
                hits = retrieve(method,q,trace)
                mid = perf_counter()
                response = generate(q,hits)
                end = perf_counter()
                pages = [h['page'] for h in hits]
                assert len(pages)==K
                p = case['page']
                row = dict(doc=doc,id=i+1,method=method,slot=slot+1,**case,**trace,
                           pages=pages,rank=pages.index(p)+1 if p in pages else None,
                           retrieval_ms=(mid-start)*1000,total_s=end-start,
                           answer=response['message']['content'],output_tokens=response.get('eval_count'),
                           input_tokens=response.get('prompt_eval_count'),model=response.get('model'))
                assert row['answer'].strip()
                print(json.dumps(row),file=log,flush=True)
            print(doc,slot+1,flush=True)
    index.client.close()


if __name__=='__main__':
    for number,(doc,entry) in enumerate(freeze().items()):
        run(doc,entry,number)
