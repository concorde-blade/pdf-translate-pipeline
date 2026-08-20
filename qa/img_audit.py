"""Find CJK (inserted) text drawn OVER images — a placement issue where the
translation box overlaps a figure. Section headings that sit on the original
banner images are intentional and will show up here; judge them by eye.

Usage:
  OUT_DIR=. python3 qa/img_audit.py
"""
import fitz

import qaenv

tot = 0
for n in range(1, qaenv.n_chapters() + 1):
    doc = fitz.open(qaenv.out_pdf(n))
    hits = []
    for pno in range(len(doc)):
        pg = doc[pno]
        imrects = [fitz.Rect(i["bbox"]) for i in pg.get_image_info()]
        if not imrects:
            continue
        for b in pg.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for l in b["lines"]:
                for s in l["spans"]:
                    if not s["font"].startswith("Songti"):
                        continue
                    sr = fitz.Rect(s["bbox"])
                    for ir in imrects:
                        inter = sr & ir
                        if (inter.width > 3 and inter.height > 3
                                and inter.width * inter.height > 15):
                            hits.append((pno + 1, round(inter.width, 1),
                                         round(inter.height, 1), s["text"][:18]))
                            break
    doc.close()
    print(f"ch{n}: {len(hits)}")
    for h in hits[:12]:
        print(f"   p{h[0]} {h[1]}x{h[2]} {h[3]!r}")
    tot += len(hits)
print("TOTAL:", tot)
