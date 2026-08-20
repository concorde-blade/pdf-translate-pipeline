"""For pages flagged by img_count.py, show exactly WHICH image bboxes are
missing (source has, output doesn't) with their pixel dimensions — so you can
tell a real lost figure from a 1px hairline / 0x0 placeholder.

Usage:
  SRC_MAP='{...}' OUT_DIR=. python3 qa/img_missing.py <n> <page1> [page2 ...]
  e.g.  python3 qa/img_missing.py 2 31 46 48
"""
import sys
from collections import Counter

import fitz

import qaenv


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    n = int(sys.argv[1])
    pages = [int(x) for x in sys.argv[2:]]
    s = fitz.open(qaenv.src_pdf(n))
    o = fitz.open(qaenv.out_pdf(n))
    for pno1 in pages:
        pno = pno1 - 1
        si = [tuple(round(v) for v in i["bbox"]) for i in s[pno].get_image_info()]
        oi = [tuple(round(v) for v in i["bbox"]) for i in o[pno].get_image_info()]
        missing = Counter(si) - Counter(oi)
        print(f"== ch{n} p{pno1}: src={len(si)} out={len(oi)} missing={sum(missing.values())}")
        for bbox, cnt in missing.items():
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            print(f"   MISSING x[{bbox[0]},{bbox[2]}] y[{bbox[1]},{bbox[3]}] {w}x{h} (x{cnt})")
    s.close()
    o.close()


if __name__ == "__main__":
    main()
