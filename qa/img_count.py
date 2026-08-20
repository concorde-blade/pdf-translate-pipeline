"""Per-page image count, source vs output — flags lost figures.

Small diffs (1-5) are usually 1px hairlines / 0x0 placeholders that are
visually imperceptible; verify with img_missing.py before worrying.

Usage:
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
    print(f"ch{n}: src={stot} out={otoff} diffpages={sdiff if sdiff else 'none'}")
    s.close()
    o.close()
