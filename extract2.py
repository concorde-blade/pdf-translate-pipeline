#!/usr/bin/env python3
"""第 2 阶段结构化提取。

对每章源 PDF 生成 ch*_full.json：所有文本子块和图片，按阅读顺序排列，
每块带一个结构角色：
  skip_*        （封面插图、页眉、页脚页码、坐标轴标签）
  chapter_no    "CHAPTER 1"
  chapter_title 开篇页的大章节名
  section       "1-1  ANALOG ELECTRONICS"（20pt 横条）
  subhead       17pt 粗体短标题（"Linear Equations"）
  checkup       "SECTION 1-1 CHECKUP"
  systernote    "S Y S TEM  N O TE"
  sysexample    "SYSTEM EXAMPLE 1-1"
  example       "EXAMPLE 1-1" 标题
  caption       "FIGURE 1-1 ..." / "TABLE 1-1 ..."
  equation      独立公式 / 符号
  body          段落正文（== 第 1 阶段 'translate' 块；携带第 1 阶段
                的 b%04d 编号，使译文库一一对应）
  image         位图插图 / 照片（大到足以算真实内容）

第 1 阶段编号精确复现：第 1 阶段 classify_block() 结果为 'translate'
的块，按相同迭代顺序获得连续编号。
"""
import json
import os
import re
import sys

import fitz

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from pipeline import block_stats, norm, page_is_cover, classify_block  # noqa: E402

SRC = {
    1: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach _1.pdf",
    2: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_2.pdf",
    3: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_3.pdf",
    4: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_4.pdf",
    5: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_5.pdf",
    6: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach_6.pdf",
    7: "/Users/concorde/Desktop/Analog fundamentals _ a systems approach _7.pdf",
}

CHAPTER_NO_RE = re.compile(r"^CHAPTER\s+\d+$")
SECTION_RE = re.compile(r"^\s*\d+\s*[–\-]\s*\d+\s+\S")
CHECKUP_RE = re.compile(r"CHECKUP", re.I)
SYSNOTE_RE = re.compile(r"S\s*Y\s*STEM\s*N\s*O\s*TE")
SYSEX_RE = re.compile(r"SYSTEM\s*EXAMPLE")
EXAMPLE_RE = re.compile(r"^EXAMPLE\s+[\dA-Z][–\-]?\d*")
CAP_RE = re.compile(r"^\s*(Figure|Fig\.?|Table)\s+[\dA-Z]", re.I)
EQ_CHARS_RE = re.compile(r"[=≈→≤≥∫√]")
WORD_RE = re.compile(r"[A-Za-z]{2,}")
FRONT_RE = re.compile(r"^(CONTENTS|PREFACE|ABOUT THE AUTHORS|ACKNOWLEDGMENTS|TO THE STUDENT|ILLUSTRATIONS OF TEXTBOOK FEATURES|FEATURES|STUDENT RESOURCES|INSTRUCTOR RESOURCES|OTHER FEATURES|END OF CHAPTER|END OF BOOK)$", re.I)


def role_of(st, ph):
    """st: 子块统计字典（含 bbox/lines/size/font）。返回角色。"""
    text = " ".join(st["lines"]).strip()
    size = st["size"]
    y0, y1 = st["bbox"][1], st["bbox"][3]
    if not text:
        return "skip_empty"
    if y1 < 0.055 * ph and st["nlines"] <= 2 and len(text) < 90:
        return "skip_header"
    if y0 > 0.94 * ph:
        return "skip_footer"
    if size <= 8.25 and len(text) / st["nlines"] < 30:
        return "skip_label"
    if CHAPTER_NO_RE.match(text):
        return "chapter_no"
    if size >= 28 and st["nlines"] <= 2:
        return "chapter_title"
    if FRONT_RE.match(text) and size >= 14:
        return "front_head"
    if size >= 18 and SECTION_RE.match(text):
        return "section"
    if CHECKUP_RE.search(text):
        return "checkup"
    if SYSNOTE_RE.search(text):
        return "systernote"
    if SYSEX_RE.search(text):
        return "sysexample"
    if EXAMPLE_RE.match(text):
        return "example"
    if CAP_RE.match(text) and size <= 12:
        return "caption"
    if size >= 16 and len(text) < 80 and st["nlines"] <= 2:
        return "subhead"
    words = WORD_RE.findall(text)
    if not words or (len(words) == 1 and len(words[0]) <= 3):
        return "symbols"
    if EQ_CHARS_RE.search(text) and len(words) <= 2 and "where" not in [w.lower() for w in words]:
        return "equation"
    return "body"


def extract_chapter(ch):
    doc = fitz.open(SRC[ch])
    entries = []   # 条目（阅读顺序）
    next_id = 0
    covers = {}
    for pno in range(len(doc)):
        ph = doc[pno].rect.height
        pw = doc[pno].rect.width
        covers[pno] = page_is_cover(doc, pno)
        items = []
        for b in doc[pno].get_text("dict").get("blocks", []):
            if b.get("type") == 0:
                for st in block_stats(doc[pno], b):
                    blk = dict(st)
                    blk["page"] = pno
                    blk["page_h"] = round(ph, 2)
                    role = "skip_cover" if covers[pno] else role_of(blk, ph)
                    blk["role"] = role
                    if not covers[pno] and classify_block(blk, False)[0] == "translate":
                        blk["id"] = "b%04d" % next_id
                        next_id += 1
                    items.append(blk)
            else:  # 图片
                bb = b["bbox"]
                area = (bb[2] - bb[0]) * (bb[3] - bb[1])
                items.append({
                    "page": pno, "page_h": round(ph, 2),
                    "bbox": [round(v, 2) for v in bb],
                    "lines": [], "nlines": 0, "size": 0.0, "font": "",
                    "role": "image", "area": round(area),
                    "wide": (bb[2] - bb[0]) > 0.9 * pw or (bb[3] - bb[1]) > 0.5 * ph,
                })
        # 阅读顺序：按 (y0, x0) 排序
        items.sort(key=lambda e: (round(e["bbox"][1], 1), e["bbox"][0]))
        for i, it in enumerate(items):
            entries.append(it)
    doc.close()
    out = os.path.join(BASE, f"ch{ch}_full.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=1)
    from collections import Counter
    c = Counter(e["role"] for e in entries)
    ids = sum(1 for e in entries if "id" in e)
    print(f"ch{ch}: 条目 {len(entries)}，带编号 {ids}（应与第 1 阶段块数一致），角色: {dict(c)}")


if __name__ == "__main__":
    for ch in (int(a) for a in sys.argv[1:]) or range(1, 8):
        extract_chapter(ch)
