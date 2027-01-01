"""Inspect distinct responses without displaying method names."""
from pathlib import Path
import hashlib
import json
import re
import sys

D = Path(__file__).parent

def key(row):
    return str(row['id'])+'-'+hashlib.sha256(row['answer'].encode()).hexdigest()[:7]

def read(doc):
    log=(D/(doc+'.jsonl')).read_bytes()
    rows=[json.loads(x) for x in log.splitlines()]
    return rows, hashlib.sha256(log).hexdigest()

def sign(doc,errors):
    rows,digest=read(doc)
    assert len(rows)==80
    assert set(errors) <= {key(r) for r in rows}
    (D/(doc+'.review.json')).write_text(json.dumps(dict(sha256=digest,errors=errors),indent=2))

if __name__=='__main__':
    rows,_=read(sys.argv[1])
    distinct={key(r):r for r in rows}
    assert len(distinct)==len(set((r["id"],r["answer"]) for r in rows))
    print(len(rows),'rows,',len(distinct),'distinct responses')
    prior={(r['doc'],r['id'],r['answer']):r for r in map(json.loads,(D.parent/'bench_unseen'/'reviewed.jsonl').read_text().splitlines())}
    for i in range(1,21):
        group=sorted(k for k in distinct if distinct[k]['id']==i)
        if not group: continue
        short=[]
        for k in group:
            r=distinct[k]
            a=' '.join(r['answer'].replace('*','').split())
            if len(sys.argv)>2:
                if str(i) in sys.argv[2:] or k in sys.argv[2:]:print(k,a.encode('ascii','replace').decode())
                continue
            if (r['doc'],i,r['answer']) in prior and prior[r['doc'],i,r['answer']]['correct']:
                continue
            if a.startswith('I could not find enough information in the documents.'):
                a='decline'
            else:
                a=re.sub(r'^Based on (the provided (documents|sources|information|text)|Source [0-9])[^,]{0,28}, ','',a)
            short.append(k.split('-')[1]+' '+a[:105])
        if len(sys.argv)==2:print(i,r['reference'],(' / '.join(short)).encode('ascii','replace').decode())
