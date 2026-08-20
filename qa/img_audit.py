"""找出绘制在图片之上的 CJK（插入）文字 —— 译文框与图重叠的
放置问题。压在原始横幅图片上的小节标题是有意为之，也会出现在
这里；请目测判断。

用法:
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
print("合计:", tot)
