#!/usr/bin/env python3
"""通用流水线：从章节 PDF 提取文本块，并把中文译文原位回填重建
（删除原文文字；图形/公式/图片保持不动）。"""
import argparse
import json
import os
import re
import sys

import fitz

BASE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(BASE, "fonts", "SongtiSC-Regular.otf")
FONT_BOLD = os.path.join(BASE, "fonts", "SongtiSC-Bold.otf")
BOLD_MIN = 12.0  # 字号 >= 此值时用宋体 Bold 渲染（小节标题、章节横条、标题）

CAPTION_RE = re.compile(r"^\s*(Table|Figure|Fig\.?|TABLE|FIGURE)\s*[A-Z0-9]", re.IGNORECASE)
WORD_RE = re.compile(r"[A-Za-z]{2,}")
# 纯数学碎片文本：二维符号（提取出来是 C0 控制字符）、大写字母变量、
# 数字、上下标、运算符 —— 不含小写字母
MATH_FRAG_RE = re.compile(
    r"^[\x00-\x1fA-Z0-9\s().,%/×÷−=≈+^|&°²³¹Α-Ω⁰-₟]*$")
LIGS = {"ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
CJK_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


def norm(s):
    for k, v in LIGS.items():
        s = s.replace(k, v)
    return s


def block_stats(page, b):
    """收集逐行统计；把跨栏合并的块按 x0 聚类拆成子块。
    返回子块统计字典列表。"""
    recs = []
    for l in b.get("lines", []):
        spans = [s for s in l.get("spans", []) if s.get("text", "").strip()]
        if not spans:
            continue
        recs.append({
            "text": norm("".join(s.get("text", "") for s in spans)),
            "x0": spans[0]["bbox"][0],
            "bbox": l["bbox"],
            "size": spans[0].get("size", 0.0),
            "font": spans[0].get("font", ""),
            "spans": spans,
        })
    if not recs:
        return []
    # 按 x0 把行聚类成栏（间隔 > 80pt 时开新簇）
    clusters = []  # 列表: (代表 x0, [记录索引])
    for i, r in enumerate(recs):
        placed = False
        for c in clusters:
            if abs(r["x0"] - c[0]) <= 40:
                c[1].append(i)
                placed = True
                break
        if not placed:
            if not clusters or any(abs(r["x0"] - c[0]) > 80 for c in clusters):
                clusters.append((r["x0"], [i]))
            else:
                # 与各簇都接近；并入最近的一簇
                c = min(clusters, key=lambda c: abs(r["x0"] - c[0]))
                c[1].append(i)
    out = []
    for _, idxs in clusters:
        rs = [recs[i] for i in idxs]
        xs0 = [r["bbox"][0] for r in rs]
        xs1 = [r["bbox"][2] for r in rs]
        ys0 = [r["bbox"][1] for r in rs]
        ys1 = [r["bbox"][3] for r in rs]
        color_chars = {}
        for r in rs:
            for s in r["spans"]:
                c = s.get("color", 0)
                color_chars[c] = color_chars.get(c, 0) + len(s.get("text", ""))
        out.append({
            "bbox": [round(min(xs0), 2), round(min(ys0), 2),
                     round(max(xs1), 2), round(max(ys1), 2)],
            "lines": [r["text"] for r in rs],
            "nlines": len(rs),
            "size": round(max(r["size"] for r in rs), 2),
            "font": rs[0]["font"],
            "color": max(color_chars, key=color_chars.get) if color_chars else 0,
        })
    return out


def page_is_cover(doc, pno):
    d = doc[pno].get_text("dict")
    big = tot = 0.0
    for b in d.get("blocks", []):
        if b.get("type") != 0:
            continue
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                if not s.get("text", "").strip():
                    continue
                a = (s["bbox"][2] - s["bbox"][0]) * (s["bbox"][3] - s["bbox"][1])
                tot += a
                if s["size"] >= 14:
                    big += a
    return tot > 0 and big / tot >= 0.7


def classify_block(blk, cover):
    """返回 (kind, reason)。kind ∈ {skip, keep, translate}。"""
    text = " ".join(blk["lines"])
    size = blk["size"]
    ph = blk["page_h"]
    y0, y1 = blk["bbox"][1], blk["bbox"][3]
    if cover:
        return "skip", "cover-art"
    if size < 7:
        return "skip", "cover-art"
    if y1 < 0.055 * ph and blk["nlines"] <= 2 and len(text) < 90:
        return "skip", "header"
    if y0 > 0.94 * ph:
        return "skip", "footer"
    if size <= 8.25 and len(text) / blk["nlines"] < 30:
        return "skip", "label"
    if CAPTION_RE.match(text):
        return "translate", "caption"
    words = WORD_RE.findall(text)
    if not words or (len(words) == 1 and len(words[0]) <= 3):
        return "keep", "symbols-only"
    if re.search(r"[=≈→]", text) and len(words) <= 2 and "where" not in [w.lower() for w in words]:
        return "keep", "equation"
    return "translate", "body"


def extract(pdf_path, out_json, start=0, end=None):
    doc = fitz.open(pdf_path)
    pages = set(range(start, min(end or len(doc), len(doc))))
    data = []
    covers = {}
    for pno in pages:
        covers[pno] = page_is_cover(doc, pno)
        page = doc[pno]
        ph = page.rect.height
        for b in page.get_text("dict").get("blocks", []):
            if b.get("type") != 0:
                continue
            for st in block_stats(page, b):
                blk = dict(st)
                blk["page"] = pno
                blk["page_h"] = round(ph, 2)
                kind, reason = classify_block(blk, covers[pno])
                blk["kind"] = kind
                blk["reason"] = reason
                if kind == "translate":
                    blk["id"] = "b%04d" % len(data)
                    data.append(blk)
    doc.close()
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("覆盖页数:", len(pages), "封面页:", [p for p, c in covers.items() if c])
    print("待翻译块数:", len(data))
    return data


def load_translations(trans_json, blk_ids):
    out = {}
    with open(trans_json, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("id") in blk_ids:
                out[obj["id"]] = obj.get("text", "")
    return out


def _stop_y_for(page_no, rect, all_blocks, page_h, lines=(), images=()):
    """插入文字允许延伸到的最低 y1。障碍是页面原始（涂黑前）的文字行
    和图片中与本单元栏位 x 范围重叠的部分 —— 另一栏的块不能挡住本栏
    空白区里的延伸（双栏页）。横跨单元底边的行/图片会阻止一切延伸。
    延伸上限为盒子高度的 2 倍。"""
    if lines:
        cand, blocked = [], False
        for bb in list(lines) + [tuple(i) for i in images]:
            r = fitz.Rect(bb)
            if r.x1 <= rect.x0 + 5 or r.x0 >= rect.x1 - 5:
                continue
            if r.y0 >= rect.y1 - 2:
                cand.append(r.y0)
            elif r.y1 > rect.y1 + 2:
                blocked = True
        below = [y for y in cand if y > rect.y0 + 1]
        if blocked:
            return rect.y1
    else:
        below = [b["bbox"][1] for b in all_blocks
                 if b["page"] == page_no and b["bbox"][1] >= rect.y1 - 2
                 and b["bbox"][3] <= page_h - 20
                 and b["bbox"][2] > rect.x0 + 5 and b["bbox"][0] < rect.x1 - 5]
    below = [y for y in below if y > rect.y0 + 1]
    if below:
        stop = min(min(below), rect.y1 + rect.height * 2.0) - 1.0
    else:
        stop = min(page_h - 8, rect.y1 + rect.height * 2.0)
    return max(stop, rect.y1)  # 永不低于盒子自身底边


def group_same_line(blks):
    """把共享同一视觉行的 (blk, t) 对聚成连通块。两块在 x 上接近
    （间隔 < 20pt，即可能相撞）且 y 上重叠超过较矮者高度的 50% 时合并
    （双栏选择题选项，或正文旁的行内标题）。返回连通块列表
    （(blk, t) 列表的列表）。"""
    n = len(blks)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(n):
        for j in range(i + 1, n):
            a = blks[i][0]["bbox"]
            b = blks[j][0]["bbox"]
            xgap = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
            oy = min(a[3], b[3]) - max(a[1], b[1])
            minh = min(a[3] - a[1], b[3] - b[1])
            if xgap < 20 and minh > 0 and oy > 0.5 * minh:
                union(i, j)
    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)
    return [[blks[i] for i in idxs] for idxs in comps.values()]


def _page_lines_and_images(doc, pno, cache):
    if pno not in cache:
        lines, images = [], []
        for b in doc[pno].get_text("dict").get("blocks", []):
            if b.get("type") == 0:
                for l in b.get("lines", []):
                    lines.append(l["bbox"])
            else:
                images.append(b["bbox"])
        cache[pno] = (lines, images)
    return cache[pno]


def _merge_safe(lines, images, union, ra, rb, pad=1.5):
    """若两块的并集矩形涂黑后只会抹掉这两块本身，则返回 True。
    并集若覆盖任何其他文字行（图内标注、第三块、公式）或任何图片
    区域，则拒绝合并 —— 例如右栏段落与左栏图注合并，否则会抹掉
    图内标注并把图注并进段落。"""
    u = fitz.Rect(union[0] - pad, union[1] - pad,
                  union[2] + pad, union[3] + pad)
    for ib in images:
        inter = u & fitz.Rect(ib)
        if inter.width > 2 and inter.height > 2:
            return False
    ea = fitz.Rect(ra[0] - 1, ra[1] - 1, ra[2] + 1, ra[3] + 1)
    eb = fitz.Rect(rb[0] - 1, rb[1] - 1, rb[2] + 1, rb[3] + 1)
    for lb in lines:
        c = fitz.Point((lb[0] + lb[2]) / 2, (lb[1] + lb[3]) / 2)
        if u.contains(c) and not ea.contains(c) and not eb.contains(c):
            return False
    return True


def _page_math_frags(doc, pno, cache):
    """被归类为 keep 的纯符号子块的 bbox —— 提取器从公式行上拆下的
    二维数学碎片（如 ΔVIN / VFL / ΔIZ 这样的分数分母）。bbox 与这类
    碎片重叠的单元，必须把涂黑范围扩展到覆盖整个碎片；部分涂黑会
    留下字形残迹（如 ΔVIN 的 'IN'）。"""
    if pno not in cache:
        ph = doc[pno].rect.height
        fr = []
        for b in doc[pno].get_text("dict").get("blocks", []):
            if b.get("type") != 0:
                continue
            for st in block_stats(doc[pno], b):
                st["page_h"] = ph
                kind, _ = classify_block(st, False)
                if kind != "keep":
                    continue
                if MATH_FRAG_RE.match(" ".join(st["lines"])):
                    fr.append(fitz.Rect(st["bbox"]))
        cache[pno] = fr
    return cache[pno]


def make_unit(blk, t):
    return {
        "page": blk["page"], "bbox": list(blk["bbox"]), "text": t,
        "size": blk["size"], "nlines": blk["nlines"],
        "color": blk.get("color", 0), "ids": [blk["id"]],
    }


def make_merged_unit(comp):
    comp = sorted(comp, key=lambda bt: (bt[0]["bbox"][1], bt[0]["bbox"][0]))
    xs0 = [b["bbox"][0] for b, _ in comp]
    ys0 = [b["bbox"][1] for b, _ in comp]
    xs1 = [b["bbox"][2] for b, _ in comp]
    ys1 = [b["bbox"][3] for b, _ in comp]
    text = " ".join(t for _, t in comp)
    first = comp[0][0]
    return {
        "page": first["page"],
        "bbox": [min(xs0), min(ys0), max(xs1), max(ys1)],
        "text": text,
        "size": max(b["size"] for b, _ in comp),
        "nlines": text.count("\n") + 1,
        "color": first.get("color", 0),
        "ids": [b["id"] for b, _ in comp],
    }


def _balanced_dict(s, i):
    """已知 s[i]=='<' 且 s[i+1]=='<', 返回配平的字典 s[i:k]。"""
    depth, k = 0, i
    while k < len(s):
        if s.startswith("<<", k):
            depth += 1
            k += 2
        elif s.startswith(">>", k):
            depth -= 1
            k += 2
            if depth == 0:
                return s[i:k]
        else:
            k += 1
    return None


def _page_colorspace_value(doc, pno):
    """从未修改的页面以 PDF 字符串形式返回 /ColorSpace 值（间接引用
    或内联字典），取不到则返回 None。apply_redactions 会把
    ICC/Separation 成员置空，所以在涂黑前捕获、涂黑后写回。"""
    obj = doc.xref_object(doc[pno].xref)
    m = re.search(r"/Resources\s+(\d+)\s+0\s+R", obj)
    if m:
        res = doc.xref_object(int(m.group(1)))
    else:
        i = obj.find("/Resources")
        if i < 0:
            return None
        j = obj.find("<<", i)
        res = _balanced_dict(obj, j) if j >= 0 else None
        if res is None:
            return None
    m2 = re.search(r"/ColorSpace\s+(\d+)\s+0\s+R", res)
    if m2:
        return f"{m2.group(1)} 0 R"
    i2 = res.find("/ColorSpace")
    if i2 < 0:
        return None
    j2 = res.find("<<", i2)
    return _balanced_dict(res, j2) if j2 >= 0 else None


_FONTOBJ = {}


def _font_obj(ffile):
    f = _FONTOBJ.get(ffile)
    if f is None:
        f = fitz.Font(fontfile=ffile)
        _FONTOBJ[ffile] = f
    return f


# CJK / 全角 / CJK 标点：任意字符处可断行。其余字符（拉丁字母、
# 数字、Ω 这类数学符号）组成不可拆分的连续串。
LAT_RUN_RE = re.compile(
    r"[^\s　-〿㐀-䶿一-鿿豈-﫿＀-￯]+")
NO_START = set("，。、；：！？．,;:!?）)】》」』％%‰")


def _atoms(text):
    atoms = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            atoms.append(("br", c))
            i += 1
        elif c == " ":
            atoms.append(("sp", c))
            i += 1
        else:
            m = LAT_RUN_RE.match(text, i)
            if m:
                atoms.append(("lat", m.group(0)))
                i = m.end()
            else:
                atoms.append(("cjk", c))
                i += 1
    return atoms


def _tail_units(body):
    """body 的尾部单元，从后往前：最长的拉丁连续串或单个 CJK 字符。
    遇到空格即停（不消费该空格）。"""
    units = []
    i = len(body)
    while i > 0:
        if body[i - 1] == " ":
            break
        m = re.search(LAT_RUN_RE.pattern + "$", body[:i])
        if m:
            units.append((m.start(), i))
            i = m.start()
        else:
            units.append((i - 1, i))
            i -= 1
    return units


def wrap_text(text, fobj, size, width):
    """词感知换行（PyMuPDF 的 insert_textbox 对 CJK 换行没问题，但会把
    拉丁/数字串从单词中间切断，如 'PGA117' -> 'P'+'GA117'）：
    - 拉丁/数字串永不拆分
    - '\\n' 仍是强制换行（列表块）
    - 禁则处理：行首禁标点跟随前一字符一同下沉
    返回的每一行实测宽度 <= width，insert_textbox 原样放置、不再重排。"""
    width = width - 0.6

    def wl(s):
        return fobj.text_length(s, fontsize=size)

    lines = []
    cur, cur_w = "", 0.0
    for kind, tok in _atoms(text):
        if kind == "br":
            if cur.strip():
                lines.append(cur.rstrip())
            cur, cur_w = "", 0.0
            continue
        if kind == "sp":
            if cur and not cur.endswith(" "):
                cur += " "
                cur_w += wl(" ")
            continue
        tw = wl(tok)
        if cur_w + tw <= width:
            cur += tok
            cur_w += tw
            continue
        if not cur.strip():
            cur, cur_w = tok, tw
            continue
        if tok in NO_START and cur.strip():
            # 禁则：行首不能是标点。把尾部单元（整个拉丁串，而不是串中
            # 单个字符）随标点一起下沉；若最后一个单元本身是标点，
            # 再多下沉一个单元，使新行以真正的字符开头。
            body = cur.rstrip()
            units = _tail_units(body)
            k = 1
            if len(units) >= 2 and body[units[0][0]] in NO_START:
                k = 2
            s = units[k - 1][0] if k <= len(units) else 0
            while s > 0 and body[s - 1] == " ":
                s -= 1
            if s > 0:
                lines.append(body[:s].rstrip())
                cur, cur_w = body[s:] + tok, wl(body[s:] + tok)
            else:
                lines.append(body)
                cur, cur_w = tok, tw
        else:
            lines.append(cur.rstrip())
            cur, cur_w = tok, tw
    if cur.strip():
        lines.append(cur.rstrip())
    return "\n".join(lines)


def insert_fitting(page, rect, text, size, nlines, color, fontname, fontfile, stop_y):
    """把文字插入 rect：先向下延伸（有界），再缩小字号。
    文字已按当前字号做了词感知预换行。成功返回 True。"""
    r, g, b = ((color >> 16) & 255) / 255, ((color >> 8) & 255) / 255, (color & 255) / 255
    H0 = rect.height
    cjk_lines = text.count("\n") + 1
    # 起始字号：行数不多于原文时保留原字号，否则按每行高度适配
    start = min(size, H0 * 1.12 / max(nlines, 1) / 1.32) if cjk_lines > nlines else size
    fobj = _font_obj(fontfile)
    # 行距阶梯：PyMuPDF 默认行距比 1.0 更松；在密集页面（章末习题区）
    # 收紧行距可保留原字号而不缩字（缩字看起来像字号混乱的页面）。
    # 优先选能放下的最松行距。
    LH_LADDER = (1.0, 0.95, 0.9, 0.85)

    def try_insert(fs, y1, lh=None):
        rr = fitz.Rect(rect)
        rr.y1 = y1
        wrapped = wrap_text(text, fobj, fs, rect.width)
        kw = {} if lh is None else {"lineheight": lh}
        return page.insert_textbox(rr, wrapped, fontsize=fs, fontname=fontname,
                                   fontfile=fontfile, color=(r, g, b),
                                   align=fitz.TEXT_ALIGN_LEFT, **kw)

    # 第 A 遍：原字号（或起始字号），逐步增高盒子；最后一次尝试必须
    # 精确落在 stop_y 上（步进递增会越过它）
    fs = size if cjk_lines <= nlines else start
    step = max(size, 10)
    y1 = rect.y1
    while y1 < stop_y:
        if try_insert(fs, y1) >= 0:
            return True
        y1 += step
    if try_insert(fs, stop_y) >= 0:
        return True
    # 第 A2 遍：全字号 + 收紧行距（保持字号统一）
    for fs_try in dict.fromkeys((size, fs)):
        for lh in LH_LADDER:
            if try_insert(fs_try, stop_y, lh) >= 0:
                return True
    # 第 B 遍：缩小字号、全延伸；先默认行距再收紧行距
    floor = max(5.0, size * 0.55, start * 0.6)
    while fs > floor:
        fs *= 0.93
        if try_insert(fs, stop_y) >= 0:
            return True
        for lh in LH_LADDER:
            if try_insert(fs, stop_y, lh) >= 0:
                return True
    # 第 C 遍：短文本的最后手段 —— 合并强制换行、极小字号
    # （项目符号+文字同一视觉行、拥挤的单行注释）
    if len(text) <= 60 and "\n" in text:
        flat = re.sub(r"\s*\n\s*", " ", text)
        fs2 = max(4.5, start * 0.55)
        while fs2 > 3.8:
            fs2 *= 0.9
            rr = fitz.Rect(rect)
            rr.y1 = stop_y
            rc = page.insert_textbox(rr, wrap_text(flat, fobj, fs2, rect.width),
                                     fontsize=fs2, fontname=fontname,
                                     fontfile=fontfile, color=(r, g, b),
                                     align=fitz.TEXT_ALIGN_LEFT)
            if rc >= 0:
                return True
    return False


def rebuild(src_pdf, dst_pdf, blocks, translations, report_path=None):
    doc = fitz.open(src_pdf)
    # 涂黑前捕获每页的 /ColorSpace：apply_redactions 会重写 /Resources
    # 并把 ICC/Separation 成员引用置空
    cs_values = {}
    for pno in range(len(doc)):
        v = _page_colorspace_value(doc, pno)
        if v is not None:
            cs_values[pno] = v
    missing = overflow = kept = merged = 0
    overflow_detail = []
    by_page = {}
    for blk in blocks:
        if blk["kind"] != "translate":
            continue
        t = translations.get(blk["id"])
        if t is None or not t.strip():
            missing += 1
            continue
        if not CJK_RE.search(t):
            # 公式/人名/数字：译者原样保留；原文排版本来就是对的
            # （二维数学、数学符号），所以不动 —— 涂黑后重插线性
            # 文本反而会破坏版式
            kept += 1
            continue
        by_page.setdefault(blk["page"], []).append((blk, t))
    units = []
    line_cache = {}
    # 在涂黑抹掉文字前捕获原始行/图片
    for pno in range(len(doc)):
        _page_lines_and_images(doc, pno, line_cache)
    for pno, blks in by_page.items():
        for comp in group_same_line(blks):
            do_merge = False
            if len(comp) == 2:
                b0, b1 = comp[0][0], comp[1][0]
                h0 = b0["bbox"][3] - b0["bbox"][1]
                h1 = b1["bbox"][3] - b1["bbox"][1]
                # 只合并"长段落 + 短兄弟块"对（选择题选项、行内标题）。
                # 等高对是并排栏（术语表）或表格单元 —— 合并会溢入空白区。
                do_merge = max(h0, h1) / max(min(h0, h1), 1e-6) > 1.25
                if do_merge:
                    # …且并集只能覆盖这两块：不含其他文字行（图内标注、
                    # 公式、第三块），也不含图片区域。右栏段落紧挨左栏
                    # 图注时能通过上面的 y/x 门槛，但其并集会抹掉图内
                    # 标注 —— 内容检查正是为了拒绝这种情况。
                    lines, images = _page_lines_and_images(doc, pno, line_cache)
                    xs0 = min(b0["bbox"][0], b1["bbox"][0])
                    ys0 = min(b0["bbox"][1], b1["bbox"][1])
                    xs1 = max(b0["bbox"][2], b1["bbox"][2])
                    ys1 = max(b0["bbox"][3], b1["bbox"][3])
                    do_merge = _merge_safe(
                        lines, images, [xs0, ys0, xs1, ys1],
                        b0["bbox"], b1["bbox"])
            if do_merge:
                units.append(make_merged_unit(comp))
                merged += 1
            else:
                for blk, t in comp:
                    units.append(make_unit(blk, t))
    frag_cache = {}
    for u in units:
        page = doc[u["page"]]
        rect = fitz.Rect(u["bbox"])
        ub = fitz.Rect(u["bbox"])
        for fr in _page_math_frags(doc, u["page"], frag_cache):
            ib = ub & fr
            if ib.width > 1 and ib.height > 1:
                rect |= fr
        page.add_redact_annot(rect + 1.5)
    for pno in range(len(doc)):
        try:
            doc[pno].apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
        except Exception as e:
            print("apply_redactions 失败，页", pno, e, file=sys.stderr)

    page_h = {b["page"]: b.get("page_h", 800) for b in blocks}
    done = 0
    registered = {}  # (页, 字体名) -> 已注册
    for u in units:
        page = doc[u["page"]]
        rect = fitz.Rect(u["bbox"])
        t = u["text"]
        if u["size"] >= BOLD_MIN:
            fname, ffile = "songti-b", FONT_BOLD
        else:
            fname, ffile = "songti-r", FONT_REG
        key = (u["page"], fname)
        if key not in registered:
            page.insert_font(fontname=fname, fontfile=ffile)
            registered[key] = True
        p_lines, p_images = line_cache.get(u["page"], ([], []))
        stop_y = _stop_y_for(u["page"], rect, blocks, page_h.get(u["page"], 800),
                             p_lines, p_images)
        try:
            ok = insert_fitting(page, rect, t, u["size"], u["nlines"],
                                u["color"], fname, ffile, stop_y)
        except Exception as e:
            print("插入失败", u["ids"], e, file=sys.stderr)
            ok = False
        if ok:
            done += 1
        else:
            overflow += 1
            print("溢出块", u["ids"], "p", u["page"], file=sys.stderr)
            overflow_detail.append({
                "id": u["ids"], "page": u["page"], "size": u["size"],
                "nlines": u["nlines"], "tw": len(t),
                "w": round(rect.width, 1), "h": round(rect.height, 1),
                "stop_margin": round(stop_y - rect.y1, 1),
                "trans": t[:120],
            })
    # 保存前恢复（已被置空的）页面颜色空间
    for pno, v in cs_values.items():
        try:
            doc.xref_set_key(doc[pno].xref, "Resources/ColorSpace", v)
        except Exception as e:
            print("颜色空间恢复失败，页", pno, e, file=sys.stderr)
    doc.subset_fonts()
    doc.save(dst_pdf, garbage=3, deflate=True)
    doc.close()
    if report_path and overflow_detail:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(overflow_detail, f, ensure_ascii=False, indent=1)
    print(f"已翻译: {done}  缺失: {missing}  溢出: {overflow}  "
          f"保留(纯ASCII): {kept}  合并组: {merged}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["extract", "build"])
    ap.add_argument("pdf")
    ap.add_argument("out")
    ap.add_argument("--blocks")
    ap.add_argument("--trans")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--report")
    args = ap.parse_args()

    if args.mode == "extract":
        extract(args.pdf, args.out, start=args.start, end=args.end)
    else:
        with open(args.blocks, "r", encoding="utf-8") as f:
            blocks = json.load(f)
        ids = {b["id"] for b in blocks if b["kind"] == "translate"}
        translations = load_translations(args.trans, ids)
        rebuild(args.pdf, args.out, blocks, translations, report_path=args.report)


if __name__ == "__main__":
    main()
