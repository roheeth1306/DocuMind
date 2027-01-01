"""Build a local audit report from reviewed, checksum-locked answer logs."""
from pathlib import Path
import hashlib
import json
import statistics
from html import escape as esc
from review import key, read

D = Path(__file__).parent
methods=['FAISS','Hybrid','Reranked','Adaptive']
docs=['bert','fed','apollo','declaration','cache']
titles=['BERT research paper','Federal Reserve report','Apollo 11 press kit','Declaration of Independence','HTTP caching standard']
rows=[]
old_dir=D.parent/'bench_unseen'
bank=(old_dir/'questions.json').read_bytes()
assert hashlib.sha256(bank).hexdigest()=='fcef235aaadf4984ffbd2336d930b23109678d89b7b20ea40b1a4a69d745416b'
questions=json.loads(bank)
for doc in docs:
    log,digest=read(doc)
    grade=json.loads((D/(doc+'.review.json')).read_text())
    assert digest==grade['sha256'] and len(log)==80
    for r in log:
        assert r['doc']==doc
        assert all(r[name]==v for name,v in questions[doc]['items'][r['id']-1].items())
        r['error']=grade['errors'].get(key(r),'')
        r['correct']=not r['error']
        rows.append(r)
data={(r['doc'],r['id'],r['method']):r for r in rows}
assert len(data)==400 and sum(not r['page'] for r in rows)==100
for m in methods:
    for slot in range(1,5):
        assert sum(r['slot']==slot and r['method']==m for r in rows)==25
for d in docs:
    for i in range(1,21):
        a=data[d,i,'Adaptive']
        assert a['reranked']==(a['rrf']<.75 or a['cosine']<.45)
        assert a['pages']==data[d,i,'Reranked' if a['reranked'] else 'Hybrid']['pages']
(D/'reviewed.jsonl').write_text(''.join(json.dumps(r)+chr(10) for r in rows),encoding='utf8')

def avg(group, key):
    return statistics.mean(r[key] for r in group)

def count(group):
    return sum(r['correct'] for r in group)

def grid(headers, values):
    return '<table><thead><tr>'+''.join(f'<th>{h}</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{v}</td>' for v in line)+'</tr>' for line in values)+'</tbody></table>'

html = ['''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DocuMind | 100 questions</title>
<style>
body{max-width:1060px;margin:4% auto;padding:0 20px 80px;font:16px/1.5 system-ui;color:#172e40;background:#fafbfc}
h1{font-size:2.3rem;letter-spacing:-1.3px;margin:8px 0}h2{margin-top:36px}small{letter-spacing:.08em;color:#176c66;font-weight:700}
table{width:100%;border-collapse:collapse;background:white;display:block;overflow:auto}
td,th{padding:13px 16px;text-align:right;white-space:nowrap;border-bottom:1px solid #dce5eb;width:15%}th{background:#193645;color:white;font-weight:500}
td:first-child,th:first-child{text-align:left}summary{cursor:pointer;padding:12px 0}details{border-bottom:1px solid #dce5eb}
article{padding:12px 16px;background:white;margin-bottom:12px;border-left:4px solid #188478}
article.fail{border-color:#be4938}.bad{color:#ab3726}.good,a{color:#00685a}article p{white-space:pre-wrap;overflow-wrap:anywhere}
select{padding:8px;margin-right:10px}nav{position:sticky;top:0;background:#fafbfc;padding:14px 0}
</style><body><small>DOCUMIND &nbsp; / &nbsp; PARSER COMPARISON</small>
<h1>Same 100 questions with upgraded extraction</h1><p>400 new answers from Qwen 3.5 4B compared with 400 saved baseline answers. Each method received the same questions and five passages per answer. Times exclude warm-up and indexing.</p>''']
routed = [r for r in rows if r["method"] == "Adaptive"]
n = sum(r["reranked"] for r in routed)
html.append(f"<p><b>Adaptive reranking</b> ran the cross-encoder on {n} questions and skipped it on {100-n}. All four pipelines ran in one interleaved evaluation. Each occupied each pass position 25 times. Accuracy measures the requested fact or correct abstention. Supporting details can still contain errors.</p>")
old={(r['doc'],r['id'],r['method']):r for r in map(json.loads,(old_dir/'reviewed.jsonl').read_text().splitlines())}
assert data.keys()==old.keys()
comparison=[]
for m in methods:
    pairs=[(old[k],r) for k,r in data.items() if r['method']==m]
    assert all(a['question']==b['question'] and a['slot']==b['slot'] and a['model']==b['model'] for a,b in pairs)
    prev,now=zip(*pairs)
    gains=sum(b['correct'] and not a['correct'] for a,b in pairs)
    losses=sum(a['correct'] and not b['correct'] for a,b in pairs)
    comparison.append([m,f"{count(prev)}% to {count(now)}%",gains,losses,
                       f"{avg(prev,'total_s'):.3f} to {avg(now,'total_s'):.3f}",
                       f"{statistics.median(a['total_s'] for a in prev):.2f} to {statistics.median(b['total_s'] for b in now):.2f}"])
    print(comparison[-1])
html.append('<h2>Before and after</h2><p>Gains and losses count individual questions that changed correctness. Times are in seconds.</p>')
html.append(grid(['Method','Accuracy','Gains','Losses','Mean seconds','Median seconds'],comparison))
html.append('<h2>New results</h2>')
summary=[]
for m in methods:
    g=[r for r in rows if r['method']==m]
    yes=[r for r in g if r['page']]
    no=[r for r in g if not r['page']]
    summary.append([m,f'{count(g)}%',f'{count(yes)}/75',f'{count(no)}/25',f'{sum(r["rank"]==1 for r in yes)}/75',f'{sum(bool(r["rank"]) for r in yes)}/75'])
    print(summary[-1])
html.append(grid(['Pipeline','Overall','Factual','Abstentions','Page first','Page in top 5'],summary))
html.append('<p>Page hits use one reference page per answerable question. Another page may contain the same fact. Abstention means correctly declining to supply a missing fact.</p><h2>Response time</h2>')
timings=[]
for m in methods:
    g=[r for r in rows if r['method']==m]
    times=sorted(r['total_s'] for r in g)
    timings.append([m,f"{avg(g,'retrieval_ms'):.1f} ms",f"{avg(g,'total_s'):.3f} s",f"{statistics.median(times):.2f} s",f"{times[94]:.2f} s",f"{avg(g,'output_tokens'):.1f}"])
    print(timings[-1])
html.append(grid(['Pipeline','Mean retrieval','Mean total','Median total','95th percentile','Mean tokens'],timings))
html.append('<p>Total time runs from query embedding to the full local answer. Longer answers generally take more time. The 95th percentile is the 95th of 100 sorted times.</p><h2>Correct answers by document</h2>')
bydoc=[]
for d,title in zip(docs,titles):
    bydoc.append([title]+[str(count([r for r in rows if r['method']==m and r['doc']==d]))+'/20' for m in methods])
    print(bydoc[-1])
html.append(grid(['PDF']+methods,bydoc))
html.append('<h2>Average seconds to complete an answer</h2>')
html.append(grid(['PDF']+methods, [[t]+[f"{avg([r for r in rows if r['method']==m and r['doc']==d],'total_s'):.2f}" for m in methods] for d,t in zip(docs,titles)]))
html.append('<h2>Adaptive decisions</h2><p>The cross-encoder is skipped when the leading passage has an RRF score of at least 0.75 and cosine similarity of at least 0.45. These groups contain different questions.</p>')
groups = []
for used in (True,False):
    g = [r for r in routed if r['reranked']==used]
    if g:
        groups.append(['Rerank' if used else 'Skip',len(g),count(g),f"{avg(g,'retrieval_ms'):.1f} ms",f"{avg(g,'total_s'):.2f} s"])
html.append(grid(['Decision','Questions','Correct','Mean retrieval','Mean total'],groups))
html.append('<h2>Document preparation</h2><p>These times are paid once per PDF. Tables count detected regions. Large or multi-page tables may span several regions.</p>')
stats=[json.loads((D/(d+'.stats.json')).read_text()) for d in docs]
html.append(grid(['PDF','OCR pages','Tables','Passages','Parse','Index'], [[t,len(x['ocr']),x['tables'],x['chunks'],f"{x['extraction_s']:.1f} s",f"{x['indexing_s']:.1f} s"] for t,x in zip(titles,stats)]))
html.append('<h2>How to interpret the change</h2><p>The old run includes three 58 to 60 second answers on question 45. The table below excludes that same question from both sets of mean times. All main results include it.</p>')
check=[]
for m in methods:
    group=[r for r in rows if r['method']==m]
    rem=[r for r in group if not (r['doc']=='apollo' and r['id']==5)]
    base=[old[r['doc'],r['id'],m] for r in rem]
    extra=int('Page 57 supports' in data['apollo',14,m]['error'])
    check.append([m,f"{avg(base,'total_s'):.3f} s",f"{avg(rem,'total_s'):.3f} s",f"{count(group)+extra}%"])
    print(check[-1])
html.append(grid(['Pipeline','Old mean, 99','New mean, 99','Alternate key, 100'],check))
html.append('<p>The main score retains the 12-hour key on page 16 for question 54. The alternative accepts the planned five-revolution delay on page 57 too. Neither accepts the different go/no-go contingency on page 75. The previous scores are unchanged under the alternative.</p>')
html.append('<h2>Review the answers</h2><p>Each row shows FAISS, hybrid and reranked results in order. Expand a question to see the reference, retrieved pages and actual responses.</p><nav><select id="doc" aria-label="Document"><option value="">All PDFs</option>'+''.join(f'<option value="{d}">{t}</option>' for d,t in zip(docs,titles))+'</select><select id="kind" aria-label="Question type"><option value="">All questions</option><option value="change">Changed correctness</option><option value="miss">Any error</option><option value="diff">Methods disagree</option><option value="absent">Missing facts</option></select></nav>')
html[-1] = html[-1].replace('FAISS, hybrid and reranked', 'FAISS, hybrid, reranked and adaptive').replace('</select></nav>', '<option value="skip">Skipped reranking</option><option value="used">Used reranking</option></select></nav>')
html.append('<p>Each PDF contributes 15 factual questions and 5 missing facts. A check marks a correct requested fact or a correct refusal. Expand a row for all answers. The page numbers link to the local PDF.</p>')
for j,d in enumerate(docs):
    for i in range(1,21):
        group=[data[d,i,m] for m in methods]
        r=group[0]
        state=('miss ' if count(group)<len(methods) else '')+('diff ' if 0<count(group)<len(methods) else '')+('absent' if not r['page'] else '')
        state += 'used' if group[-1]['reranked'] else 'skip'
        if any(a['correct']!=old[d,i,a['method']]['correct'] for a in group):
            state+=' change'
        flags=' '.join('<b class="good">&#10003;</b>' if a['correct'] else '<b class="bad">&#10007;</b>' for a in group)
        ref=f'<a href="../tests/fixtures/{d}.pdf#page={r["page"]}">p. {r["page"]}</a>' if r['page'] else 'Missing fact'
        html.append(f'<details data-doc="{d}" data-kind="{state}"><summary>{flags} &nbsp; {20*j+i}. {esc(r["question"])}</summary><p>{titles[j]} &middot; {ref} &middot; {esc(r["reference"])}</p>')
        for a in group:
            prior=old[d,i,a['method']]
            route = ''
            if a['method'] == 'Adaptive':
                route = ' &middot; '+ ('Reranked' if a['reranked'] else 'Skipped') + f" (RRF {a['rrf']:.3f}, cosine {a['cosine']:.3f})"
            html.append(f"""<article class="{'fail' if a['error'] else ''}"><b>{a['method']} &middot; {esc(a['error']) or 'Correct'}</b> &nbsp; {a['total_s']:.2f} s &middot; pages {a['pages']}{route}<p>{esc(a['answer'])}</p><details class="prior"><summary>Previous answer &middot; {esc(prior['error']) or 'Correct'} &middot; {prior['total_s']:.2f} s &middot; pages {prior['pages']}</summary><p>{esc(prior['answer'])}</p></details></article>""")
        html.append('</details>')
html.append('''<script>
const doc=document.querySelector('#doc'),kind=document.querySelector('#kind');
document.querySelector('nav').onchange=()=>document.querySelectorAll('details[data-doc]').forEach(x=>x.hidden=(doc.value && x.dataset.doc!==doc.value)||!x.dataset.kind.includes(kind.value))
</script></body></html>''')
(D/'results.html').write_text(''.join(html),encoding='utf8')
