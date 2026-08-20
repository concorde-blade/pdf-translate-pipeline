"""Find small (< 7.2pt) blocks whose translation has no CJK — dense tables /
labels that were skipped or kept in English.

Usage:
  TRANS_DIR=. python3 qa/small_table_scan.py
"""
import json
import re

import qaenv

CJK = re.compile(r"[㐀-䶿一-鿿]")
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
        if b["kind"] != "translate" or b["size"] >= 7.2:
            continue
        t = tr.get(b["id"], "")
        if not CJK.search(t):
            hits.append((b["page"] + 1, b["id"], round(b["size"], 1),
                         " ".join(b["lines"])[:50], t[:30]))
    if hits:
        print(f"== ch{n}: {len(hits)} small untranslated blocks")
        for h in hits[:15]:
            print(f"   p{h[0]} {h[1]} sz{h[2]} src={h[3]!r} tr={h[4]!r}")
        tot += len(hits)
print("TOTAL small untranslated:", tot)
