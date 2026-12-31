"""Compare one selected PDF at a time. Questions use page|reference|question."""
import json
from pathlib import Path
from time import perf_counter, sleep
import faiss
from benchmark import METHODS, K, generate, build_index, chunk_pages, extract_pages, embed_texts, search

ROOT = Path('bench100')
DOCS = ['rfc9110','attention','constitution','berkshire','climate']


def run(doc):
    pdf = Path('tests/fixtures') / (doc + '.pdf')
    source = ROOT / (doc + '.txt')
    for _ in range(300):
        if source.exists():
            break
        sleep(2)
    cases = [line.split('|') for line in source.read_text(encoding='utf-8-sig').splitlines() if line]
    assert len(cases)==20 and sum(p=='0' for p,_,_ in cases)==5
    output = ROOT / (doc + '.jsonl')
    if output.exists() and len(output.read_text(encoding='utf8').splitlines())==60:
        return
    chunks = chunk_pages(extract_pages(str(pdf)),pdf.name)
    index = build_index(chunks)
    flat = faiss.IndexFlatIP(index.vectors.shape[1])
    flat.add(index.vectors)

    def retrieve(method, q):
        if method=='Reranked':
            return search(index,chunks,q,K,pdf.name,mode="always")
        query = embed_texts([q])
        if method=='FAISS':
            ids=flat.search(query,K)[1][0]
        else:
            ids=index.candidates(q,query[0],20,pdf.name)[:K]
        return [chunks[i] for i in ids]

    for m in METHODS:
        hits=retrieve(m,'What is this document about?')
    generate('Give the topic in three words.', hits)
    print(doc,len(chunks),flush=True)
    with output.open('w',encoding='utf8') as f:
        for slot in range(3):
            for i,(p,key,q) in enumerate(cases):
                method=METHODS[(i+slot+DOCS.index(doc))%3]
                start=perf_counter()
                hits=retrieve(method,q)
                mid=perf_counter()
                out=generate(q,hits)
                end=perf_counter()
                pages=[h['page'] for h in hits]
                row=dict(doc=doc,id=i+1,method=method,question=q,reference=key,
                         page=int(p),pages=pages,rank=pages.index(int(p))+1 if int(p) in pages else None,
                         retrieval_ms=(mid-start)*1000,total_s=end-start,
                         answer=out['message']['content'],output_tokens=out.get('eval_count'))
                print(json.dumps(row),file=f,flush=True)
            print(doc,slot+1,flush=True)
    index.client.close()


if __name__=='__main__':
    for doc in DOCS:
        run(doc)
