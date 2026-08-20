#!/usr/bin/env python3
"""Shared pipeline: extract text blocks from a chapter PDF, and rebuild it
with translated Chinese blocks inserted in place (original text removed,
graphics/formulas/images untouched)."""
import argparse
import json
import os
import re
import sys

import fitz

BASE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(BASE, "fonts", "SongtiSC-Regular.otf")
FONT_BOLD = os.path.join(BASE, "fonts", "SongtiSC-Bold.otf")
BOLD_MIN = 12.0  # size >= this renders in Songti Bold (subheads, section bars, titles)

CAPTION_RE = re.compile(r"^\s*(Table|Figure|Fig\.?|TABLE|FIGURE)\s*[A-Z0-9]", re.IGNORECASE)
WORD_RE = re.compile(r"[A-Za-z]{2,}")
# pure math-fragment text: 2-D glyphs (extract as C0 control chars),
# uppercase variables, digits, sub/superscripts, operators — no lowercase
MATH_FRAG_RE = re.compile(
    r"^[\x00-\x1fA-Z0-9\s().,%/×÷−=≈+^|&°²³¹Α-Ω⁰-₟]*$")
LIGS = {"ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
CJK_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


def norm(s):
    for k, v in LIGS.items():
        s = s.replace(k, v)
    return s


def block_stats(page, b):
    """Collect per-line stats; split column-merged blocks by x0 clusters.
    Returns a list of sub-block stat dicts."""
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
    # cluster lines into columns by x0 (gap > 80pt starts a new cluster)
    clusters = []  # list of (rep_x0, [rec indices])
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
                # close to all clusters; attach to nearest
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
    """Return (kind, reason). kind in {skip, keep, translate}."""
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
    print("pages covered:", len(pages), "covers:", [p for p, c in covers.items() if c])
    print("translate blocks:", len(data))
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
    """Lowest y1 the inserted text may extend to. Obstacles are the page's
    original (pre-redaction) text lines and images whose x-range overlaps
    this unit's column band — the other column's blocks must not block
    growth into this column's blank space (two-column pages). A line/image
    straddling the unit's bottom edge blocks all growth. Growth is capped
    at 2x the box height."""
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
    return max(stop, rect.y1)  # never above the box's own bottom edge


def group_same_line(blks):
    """Group (blk, t) pairs sharing a visual line into components. Two blocks
    merge when they are close in x (gap < 20pt, i.e. able to collide) and
    overlap in y by > 50% of the shorter height (two-column MC options, or an
    inline heading beside body text). Returns a list of components (lists of
    (blk, t))."""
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
    """True if the union rect of two blocks, once redacted, would wipe
    ONLY the two blocks themselves. Reject the merge if the union covers
    any other text line (figure labels, a third block, math) or any
    image region — e.g. a right-column paragraph merged with a
    left-column figure caption would otherwise erase the figure's
    labels and inline the caption into the paragraph."""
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
    """Bboxes of keep-classified pure-symbol sub-blocks — 2-D math pieces
    the extractor split off from their equation line (fraction
    denominators like ΔVIN / VFL / ΔIZ). A unit whose bbox overlaps such
    a fragment must extend its redaction to cover the WHOLE fragment; a
    partial redaction leaves glyph remnants (e.g. 'IN' of ΔVIN)."""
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
    """Given s[i]=='<' and s[i+1]=='<', return s[i:k] for the balanced dict."""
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
    """Return the page's /ColorSpace value as a PDF string (indirect ref or
    inline dict) from the UNMODIFIED page, or None. apply_redactions nulls
    the ICC/Separation members, so we capture this before redacting and
    write it back after."""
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


# CJK / fullwidth / CJK-punct: breakable at any char. Anything else (latin,
# digits, math glyphs like Ω) forms an unbreakable run.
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
    """Tail units of body, last-first: maximal latin runs or single CJK chars.
    Stops (without consuming) at a space."""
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
    """Word-aware wrap (PyMuPDF's insert_textbox breaks CJK fine but slices
    latin/digit runs mid-word, e.g. 'PGA117' -> 'P'+'GA117'):
    - latin/digit runs never split
    - '\\n' stays a forced break (list blocks)
    - kinsoku: no-start punctuation is pulled down with the previous char
    Every returned line measures <= width, so insert_textbox places them
    verbatim without re-wrapping."""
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
            # kinsoku: never start a line with punctuation. Pull tail units
            # (whole latin runs, never single chars of a run) down with the
            # punctuation; if the last unit is itself punctuation, pull one
            # more unit down so the new line starts with a real char.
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
    """Insert text into rect, extending downward (bounded) then shrinking font.
    Text is pre-wrapped word-awarely at the current font size. Returns True
    on success."""
    r, g, b = ((color >> 16) & 255) / 255, ((color >> 8) & 255) / 255, (color & 255) / 255
    H0 = rect.height
    cjk_lines = text.count("\n") + 1
    # start font: keep original size if fewer/equal lines, else fit per-line height
    start = min(size, H0 * 1.12 / max(nlines, 1) / 1.32) if cjk_lines > nlines else size
    fobj = _font_obj(fontfile)
    # leading ladder: PyMuPDF's default line spacing is looser than 1.0; on
    # cramped pages (end-of-chapter problem sets) tightening it keeps the
    # original font size instead of shrinking it (which reads as a
    # mixed-size page). Loosest leading that fits is preferred.
    LH_LADDER = (1.0, 0.95, 0.9, 0.85)

    def try_insert(fs, y1, lh=None):
        rr = fitz.Rect(rect)
        rr.y1 = y1
        wrapped = wrap_text(text, fobj, fs, rect.width)
        kw = {} if lh is None else {"lineheight": lh}
        return page.insert_textbox(rr, wrapped, fontsize=fs, fontname=fontname,
                                   fontfile=fontfile, color=(r, g, b),
                                   align=fitz.TEXT_ALIGN_LEFT, **kw)

    # pass A: original size (or start), grow height in steps; the last
    # attempt must land exactly on stop_y (step increments overshoot it)
    fs = size if cjk_lines <= nlines else start
    step = max(size, 10)
    y1 = rect.y1
    while y1 < stop_y:
        if try_insert(fs, y1) >= 0:
            return True
        y1 += step
    if try_insert(fs, stop_y) >= 0:
        return True
    # pass A2: full size with tightened leading (keeps font size uniform)
    for fs_try in dict.fromkeys((size, fs)):
        for lh in LH_LADDER:
            if try_insert(fs_try, stop_y, lh) >= 0:
                return True
    # pass B: shrink font, full extension; default then tightened leading
    floor = max(5.0, size * 0.55, start * 0.6)
    while fs > floor:
        fs *= 0.93
        if try_insert(fs, stop_y) >= 0:
            return True
        for lh in LH_LADDER:
            if try_insert(fs, stop_y, lh) >= 0:
                return True
    # pass C: last resort for short text — collapse forced line breaks,
    # tiny font (bullet+text on one visual line, cramped single-line notes)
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
    # capture each page's /ColorSpace BEFORE redaction: apply_redactions
    # rewrites /Resources and nulls the ICC/Separation member refs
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
            # formulas / names / numbers: translator left them as-is; the
            # original is already correctly typeset (2-D math, math glyphs),
            # so leave it untouched — redacting+reinserting linear text would
            # destroy the layout
            kept += 1
            continue
        by_page.setdefault(blk["page"], []).append((blk, t))
    units = []
    line_cache = {}
    # capture original lines/images BEFORE redactions erase text
    for pno in range(len(doc)):
        _page_lines_and_images(doc, pno, line_cache)
    for pno, blks in by_page.items():
        for comp in group_same_line(blks):
            do_merge = False
            if len(comp) == 2:
                b0, b1 = comp[0][0], comp[1][0]
                h0 = b0["bbox"][3] - b0["bbox"][1]
                h1 = b1["bbox"][3] - b1["bbox"][1]
                # merge only a long-paragraph + short-sibling pair (MC options,
                # inline heading). Equal-height pairs are parallel columns
                # (glossary) or table cells — merging them overflows to blank.
                do_merge = max(h0, h1) / max(min(h0, h1), 1e-6) > 1.25
                if do_merge:
                    # ...and the union must cover nothing but the two blocks:
                    # no other text line (figure labels, math, a third block)
                    # and no image region. A right-column paragraph running
                    # beside a left-column figure caption passes the y/x gates
                    # above, yet its union would erase the figure's labels —
                    # the content check rejects exactly that.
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
            print("apply_redactions failed page", pno, e, file=sys.stderr)

    page_h = {b["page"]: b.get("page_h", 800) for b in blocks}
    done = 0
    registered = {}  # (pno, fname) -> True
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
            print("insert failed", u["ids"], e, file=sys.stderr)
            ok = False
        if ok:
            done += 1
        else:
            overflow += 1
            print("OVERFLOW", u["ids"], "p", u["page"], file=sys.stderr)
            overflow_detail.append({
                "id": u["ids"], "page": u["page"], "size": u["size"],
                "nlines": u["nlines"], "tw": len(t),
                "w": round(rect.width, 1), "h": round(rect.height, 1),
                "stop_margin": round(stop_y - rect.y1, 1),
                "trans": t[:120],
            })
    # restore the (nulled) page colorspaces before saving
    for pno, v in cs_values.items():
        try:
            doc.xref_set_key(doc[pno].xref, "Resources/ColorSpace", v)
        except Exception as e:
            print("colorspace restore failed page", pno, e, file=sys.stderr)
    doc.subset_fonts()
    doc.save(dst_pdf, garbage=3, deflate=True)
    doc.close()
    if report_path and overflow_detail:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(overflow_detail, f, ensure_ascii=False, indent=1)
    print("translated:", done, "missing:", missing, "overflow:", overflow,
          "kept-asciionly:", kept, "merged-groups:", merged)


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
