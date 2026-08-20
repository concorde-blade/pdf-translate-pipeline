"""Find blocks whose translation has no CJK but whose source has a 3+ word
English phrase — i.e. possibly-missed translations (vs. legitimately kept
product names / credits).

Usage:
  TRANS_DIR=. OUT_DIR=. python3 qa/missed_english_scan.py
"""
import json
import re

import qaenv

CJK = re.compile(r"[㐀-䶿一-鿿]")
PHRASE = re.compile(r"(?:[A-Za-z]{2,}\s+){2,}[A-Za-z]{2,}")
tot = 0
for n in range(1, qaenv.n_chapters() + 1):
    base = qaenv.trans_dir()
    blocks = json.load(open(f"{base}/ch{n}_blocks.json"))
    tr = {}
    for line in open(f"{base}/ch{n}_translations.jsonl"):
        if line.strip():
            d = json.loads(line)
            tr[d["id"]] = d["text"]
    hits = []
    for b in blocks:
        if b["kind"] != "translate":
            continue
        t = tr.get(b["id"], "")
        if CJK.search(t):
            continue
        src = " ".join(b["lines"])
        if PHRASE.search(src) and not PHRASE.search(t.replace(" ", "")):
            hits.append((b["page"] + 1, b["id"], round(b["size"], 1), src[:60]))
    if hits:
        print(f"== ch{n}: {len(hits)} possibly-missed English phrases")
        for h in hits[:20]:
            print(f"   p{h[0]} {h[1]} sz{h[2]} {h[3]!r}")
        tot += len(hits)
print("TOTAL possibly-missed:", tot)
