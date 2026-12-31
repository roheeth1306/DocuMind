"""Reuse the original questions, PDF hashes, rotation, prompt and four methods."""
import hashlib
from pathlib import Path
from benchmark_unseen import freeze, run, ROOT

if __name__ == '__main__':
    out = Path('bench_parsed')
    out.mkdir(exist_ok=True)
    assert hashlib.sha256((ROOT/'questions.json').read_bytes()).hexdigest() == 'fcef235aaadf4984ffbd2336d930b23109678d89b7b20ea40b1a4a69d745416b'
    for number, (doc, entry) in enumerate(freeze().items()):
        run(doc, entry, number, output=out)
