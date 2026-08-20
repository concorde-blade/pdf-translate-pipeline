"""对 img_count.py 标记的页面，显示到底缺哪些图片 bbox（源有、
输出无）及其像素尺寸 —— 以便区分真丢图和 1px 细线 / 0x0 占位图。

用法:
  SRC_MAP='{...}' OUT_DIR=. python3 qa/img_missing.py <n> <page1> [page2 ...]
  例:  python3 qa/img_missing.py 2 31 46 48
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
        print(f"== ch{n} p{pno1}: 源={len(si)} 输出={len(oi)} 缺失={sum(missing.values())}")
        for bbox, cnt in missing.items():
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            print(f"   缺失 x[{bbox[0]},{bbox[2]}] y[{bbox[1]},{bbox[3]}] {w}x{h} (x{cnt})")
    s.close()
    o.close()


if __name__ == "__main__":
    main()
