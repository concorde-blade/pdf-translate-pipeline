"""逐页图片数量：源 vs 输出 —— 标记丢失的图。

小差异（1-5）通常是 1px 细线 / 0x0 占位图，肉眼不可见；
先别慌，用 img_missing.py 核实。

用法:
  SRC_MAP='{"1":"/src/1.pdf","2":"/src/2.pdf"}' OUT_DIR=. python3 qa/img_count.py
"""
import fitz

import qaenv

for n in range(1, qaenv.n_chapters() + 1):
    s = fitz.open(qaenv.src_pdf(n))
    o = fitz.open(qaenv.out_pdf(n))
    sdiff = []
    for pno in range(min(len(s), len(o))):
        sc = len(s[pno].get_image_info())
        oc = len(o[pno].get_image_info())
        if sc != oc:
            sdiff.append((pno + 1, sc, oc))
    stot = sum(len(s[p].get_image_info()) for p in range(len(s)))
    otoff = sum(len(o[p].get_image_info()) for p in range(len(o)))
    print(f"ch{n}: 源={stot} 输出={otoff} 差异页={sdiff if sdiff else '无'}")
    s.close()
    o.close()
