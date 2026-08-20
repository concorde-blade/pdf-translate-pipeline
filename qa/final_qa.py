"""对构建输出 PDF 的综合终检：
  1. 异常小字号 (< 7.2pt) CJK 段（字号错乱指标）
  2. 遗留占位符（（公式）/ TODO / XXX）
  3. 英文单词中间断行（启发式很吵 —— 抽样目检）
  4. 文件完整性 / 页数

注意: 检查 3 标记所有"小写字母结尾 + 下一行小写字母开头"的行对，
其中包括正常的单词边界换行，所以多数命中是误报 —— 应目检命中
最密的页面，而不是相信计数。

用法:
  OUT_DIR=. python3 qa/final_qa.py
"""
import os
import re

import fitz

import qaenv

PLACEHOLDERS = ["（公式）", "TODO", "XXX", "[公式]", "【公式】"]


def spans_by_page(doc):
    out = []
    for pno in range(len(doc)):
        for b in doc[pno].get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for l in b["lines"]:
                for s in l["spans"]:
                    out.append(s)
    return out


print("=== 1. <7.2pt CJK 段（字号错乱）===")
tot_small = 0
for n in range(1, qaenv.n_chapters() + 1):
    doc = fitz.open(qaenv.out_pdf(n))
    small, sizes = 0, {}
    for s in spans_by_page(doc):
        if s["font"].startswith("Songti") and s["size"] < 7.2:
            small += 1
            k = round(s["size"], 1)
            sizes[k] = sizes.get(k, 0) + 1
    doc.close()
    tot_small += small
    dist = ", ".join(f"{k}pt×{v}" for k, v in sorted(sizes.items()))
    print(f"  ch{n}: {small}  ({dist})")
print(f"  共 <7.2pt: {tot_small}\n")

print("=== 2. 遗留占位符 ===")
tot_ph = 0
for n in range(1, qaenv.n_chapters() + 1):
    doc = fitz.open(qaenv.out_pdf(n))
    for pno in range(len(doc)):
        t = doc[pno].get_text()
        for ph in PLACEHOLDERS:
            if ph in t:
                print(f"  ch{n} p{pno + 1}: {ph} ×{t.count(ph)}")
                tot_ph += t.count(ph)
    doc.close()
print(f"  占位符共: {tot_ph}\n")

print("=== 3. 英文单词中间断行（噪音大 —— 需目检）===")
tot_split = 0
for n in range(1, qaenv.n_chapters() + 1):
    doc = fitz.open(qaenv.out_pdf(n))
    hits = []
    for pno in range(len(doc)):
        lines = []
        for b in doc[pno].get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for l in b["lines"]:
                txt = "".join(s["text"] for s in l["spans"]).strip()
                if txt:
                    lines.append((l["bbox"][1], l["bbox"][0], txt))
        lines.sort()
        for a in range(len(lines) - 1):
            ya, xa, ta = lines[a]
            yb, xb, tb = lines[a + 1]
            if abs(xa - xb) < 30 and 0 < (yb - ya) < 18:
                m1 = re.search(r"([a-z])$", ta)
                m2 = re.match(r"^([a-z])", tb)
                if m1 and m2 and not ta.endswith("-"):
                    hits.append((pno + 1, ta[-25:], tb[:25]))
    doc.close()
    print(f"  ch{n}: {len(hits)}")
    tot_split += len(hits)
print(f"  共（含误报）: {tot_split}\n")

print("=== 4. 文件完整性 / 页数 ===")
tot_pages = 0
for n in range(1, qaenv.n_chapters() + 1):
    f = qaenv.out_pdf(n)
    doc = fitz.open(f)
    tot_pages += len(doc)
    print(f"  ch{n}: {len(doc)} pages, {os.path.getsize(f) // 1024} KB")
    doc.close()
print(f"  共: {tot_pages} 页")
