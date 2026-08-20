#!/usr/bin/env python3
"""Clean merged ch*_translations.jsonl in place:
- U+3000 ideographic space -> single ASCII space
- collapse 2+ ASCII spaces to one
- exactly one halfwidth space at CJK<->Latin/digit boundaries (add if missing)
Idempotent."""
import glob
import json
import re

BASE = "/Users/concorde/Desktop/translation"
CJK = "㐀-䶿一-鿿豈-﫿"
BOUND_RL = re.compile(f"([{CJK}])([A-Za-z0-9])")
BOUND_LR = re.compile(f"([A-Za-z0-9])([{CJK}])")
MULTI_SP = re.compile(r" {2,}")


def clean(t):
    t = t.replace("　", " ")
    t = MULTI_SP.sub(" ", t)
    t = BOUND_RL.sub(r"\1 \2", t)
    t = BOUND_LR.sub(r"\1 \2", t)
    return t


for f in sorted(glob.glob(f"{BASE}/ch[1-7]_translations.jsonl")):
    out = []
    n = tot = 0
    for line in open(f, encoding="utf-8"):
        s = line.strip()
        if not s:
            continue
        obj = json.loads(s)
        tot += 1
        t2 = clean(obj["text"])
        if t2 != obj["text"]:
            n += 1
        obj["text"] = t2
        out.append(json.dumps(obj, ensure_ascii=False))
    with open(f, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print(f.split("/")[-1], "changed", n, "/", tot)
