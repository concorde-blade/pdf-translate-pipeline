#!/usr/bin/env python3
"""Post-process chN_blocks.json in place (ids unchanged):
1. recompute `size` as char-weighted dominant span size when the stored
   max-size is an outlier (mixed display-heading + body blocks);
2. reclassify equation-label blocks (contain =/≈/→/±, <=3 alpha-words,
   no function words, no 'where') from translate to keep.
"""
import json
import re

import fitz

BASE = "/Users/concorde/Desktop/translation"
PDFS = {
    1: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach _1.pdf",
    2: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_2.pdf",
    3: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_3.pdf",
    4: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_4.pdf",
    5: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_5.pdf",
    6: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_6.pdf",
    7: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach _7.pdf",
}
WORD_RE = re.compile(r"[A-Za-z]{2,}")
FUNC = {"the", "and", "for", "with", "from", "that", "this", "into", "over",
        "under", "between", "when", "than", "then", "they", "their", "what",
        "which", "were", "were", "are", "was", "will", "can", "may", "have",
        "has", "had", "been", "being", "each", "such", "more", "most", "also"}


def dominant_size(page, bbox):
    x0, y0, x1, y1 = bbox
    sizes = {}
    d = page.get_text("dict")
    for b in d.get("blocks", []):
        if b.get("type") != 0:
            continue
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                t = s.get("text", "")
                if not t.strip():
                    continue
                sb = s["bbox"]
                cx, cy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
                if x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2:
                    key = round(s.get("size", 0), 1)
                    sizes[key] = sizes.get(key, 0) + len(t)
    if not sizes:
        return None
    return max(sizes, key=sizes.get)


def should_keep_label(text):
    if not re.search(r"[=≈→±]", text):
        return False
    words = [w.lower() for w in WORD_RE.findall(text)]
    if len(words) > 3:
        return False
    if any(w in FUNC and len(w) >= 3 for w in words):
        return False
    if "where" in words:
        return False
    return True


for ch in range(1, 8):
    path = f"{BASE}/ch{ch}_blocks.json"
    blocks = json.load(open(path))
    doc = fitz.open(PDFS[ch])
    n_size = n_keep = 0
    for blk in blocks:
        if blk["kind"] != "translate":
            continue
        if should_keep_label(" ".join(blk["lines"])):
            blk["kind"] = "keep"
            blk["reason"] = "equation-label"
            n_keep += 1
            print(f"ch{ch} KEEP {blk['id']}: {' '.join(blk['lines'])[:60]!r}")
            continue
        dom = dominant_size(doc[blk["page"]], blk["bbox"])
        if dom and blk["size"] > dom * 1.4:
            print(f"ch{ch} SIZE {blk['id']}: {blk['size']} -> {dom}  "
                  f"{' '.join(blk['lines'])[:50]!r}")
            blk["size"] = dom
            n_size += 1
    doc.close()
    json.dump(blocks, open(path, "w"), ensure_ascii=False, indent=1)
    print(f"ch{ch}: size-fixed {n_size}, kept {n_keep}")
print("done")
