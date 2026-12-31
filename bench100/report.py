"""Build a local audit report from reviewed, checksum-locked answer logs."""
from pathlib import Path
import hashlib
import json
import statistics
import sys

adaptive = "--adaptive" in sys.argv
from html import escape as esc

D = Path(__file__).parent
methods = ['FAISS','Hybrid','Reranked']
docs = ['rfc9110','attention','constitution','berkshire','climate']
titles = ['HTTP standard','Transformer paper','US Constitution','Shareholder letter','IPCC climate summary']
rows = []
for doc in docs:
    log = (D / (doc+'.jsonl')).read_bytes()
    grade = json.loads((D / (doc+'.review.json')).read_text())
    assert hashlib.sha256(log).hexdigest() == grade['sha256'], 'Re-review changed answers'
    errors = grade['errors']
    for line in log.splitlines():
        r = json.loads(line)
        r['error'] = errors.get(r['method'][0]+str(r['id']), '')
        r['correct'] = not r['error']
        rows.append(r)
if adaptive:
    methods.append("Adaptive")
    baseline = {(r['doc'], r['id'], r['method']): r for r in rows}
    log = (D / "adaptive.jsonl").read_bytes()
    grade = json.loads((D / "adaptive.review.json").read_text())
    assert hashlib.sha256(log).hexdigest() == grade['sha256']
    for line in log.splitlines():
        r = json.loads(line)
        method = "Reranked" if r["reranked"] else "Hybrid"
        prior = baseline[r["doc"], r["id"], method]
        assert all(r[k] == prior[k] for k in ("question", "page", "reference", "pages"))
        if r["answer"] == prior["answer"]:
            r["error"] = prior["error"]
        else:
            r["error"] = grade["changes"][r["doc"] + str(r["id"])]
        r["correct"] = not r["error"]
        rows.append(r)
data = {(r['doc'], r['id'], r['method']): r for r in rows}
assert len(rows) == len(data) == 100 * len(methods)
assert sum(not r['page'] for r in rows)==25 * len(methods)
prefix = "four-" if adaptive else ""
(D/(prefix+'reviewed.jsonl')).write_text(''.join(json.dumps(r)+chr(10) for r in rows),encoding='utf8')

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
</style><body><small>DOCUMIND &nbsp; / &nbsp; LOCAL BENCHMARK</small>
<h1>100 questions across five PDFs</h1><p>300 answers from Qwen 3.5 4B. Each method received the same questions and five passages per answer. Times exclude warm-up and indexing.</p>''']
if adaptive:
    html[0] = html[0].replace("300 answers", "400 answers")
    routed = [r for r in rows if r["method"] == "Adaptive"]
    n = sum(r["reranked"] for r in routed)
    html.append(f"<p><b>Adaptive reranking</b> ran the cross-encoder on {n} questions and skipped it on {100-n}. The adaptive run is compared with the three previously recorded runs. Accuracy measures the requested fact or correct abstention. Supporting details can still contain errors.</p>")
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
if adaptive:
    html.append('<h2>Adaptive decisions</h2><p>The cross-encoder is skipped when the leading passage has an RRF score of at least 0.75 and cosine similarity of at least 0.45. These groups contain different questions.</p>')
    groups = []
    for used in (True,False):
        g = [r for r in routed if r['reranked']==used]
        if g:
            groups.append(['Rerank' if used else 'Skip',len(g),count(g),f"{avg(g,'retrieval_ms'):.1f} ms",f"{avg(g,'total_s'):.2f} s"])
    html.append(grid(['Decision','Questions','Correct','Mean retrieval','Mean total'],groups))
html.append('<h2>Review the answers</h2><p>Each row shows FAISS, hybrid and reranked results in order. Expand a question to see the reference, retrieved pages and actual responses.</p><nav><select id="doc" aria-label="Document"><option value="">All PDFs</option>'+''.join(f'<option value="{d}">{t}</option>' for d,t in zip(docs,titles))+'</select><select id="kind" aria-label="Question type"><option value="">All questions</option><option value="miss">Any error</option><option value="diff">Methods disagree</option><option value="absent">Missing facts</option></select></nav>')
if adaptive:
    html[-1] = html[-1].replace('FAISS, hybrid and reranked', 'FAISS, hybrid, reranked and adaptive').replace('</select></nav>', '<option value="skip">Skipped reranking</option><option value="used">Used reranking</option></select></nav>')
for j,d in enumerate(docs):
    for i in range(1,21):
        group=[data[d,i,m] for m in methods]
        r=group[0]
        state=('miss ' if count(group)<len(methods) else '')+('diff ' if 0<count(group)<len(methods) else '')+('absent' if not r['page'] else '')
        if adaptive:
            state += 'used' if group[-1]['reranked'] else 'skip'
        flags=' '.join('<b class="good">&#10003;</b>' if a['correct'] else '<b class="bad">&#10007;</b>' for a in group)
        ref=f'<a href="../tests/fixtures/{d}.pdf#page={r["page"]}">p. {r["page"]}</a>' if r['page'] else 'Missing fact'
        html.append(f'<details data-doc="{d}" data-kind="{state}"><summary>{flags} &nbsp; {20*j+i}. {esc(r["question"])}</summary><p>{titles[j]} &middot; {ref} &middot; {esc(r["reference"])}</p>')
        for a in group:
            route = ''
            if a['method'] == 'Adaptive':
                route = ' &middot; '+ ('Reranked' if a['reranked'] else 'Skipped') + f" (RRF {a['rrf']:.3f}, cosine {a['cosine']:.3f})"
            html.append(f"""<article class="{'fail' if a['error'] else ''}"><b>{a['method']} &middot; {esc(a['error']) or 'Correct'}</b> &nbsp; {a['total_s']:.2f} s &middot; pages {a['pages']}{route}<p>{esc(a['answer'])}</p></article>""")
        html.append('</details>')
html.append('''<script>
const doc=document.querySelector('#doc'),kind=document.querySelector('#kind');
document.querySelector('nav').onchange=()=>document.querySelectorAll('details').forEach(x=>x.hidden=(doc.value && x.dataset.doc!==doc.value)||!x.dataset.kind.includes(kind.value))
</script></body></html>''')
(D/(prefix+'results.html')).write_text(''.join(html),encoding='utf8')
