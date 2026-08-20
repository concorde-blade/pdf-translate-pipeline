#!/usr/bin/env python3
"""把 PDF 的选定页渲染成 PNG，供视觉检查。
用法: python3 qa_render.py <pdf> <p1> [p2 ...]（页码从 0 起）"""
import sys

import fitz


def main():
    pdf = sys.argv[1]
    pages = [int(p) for p in sys.argv[2:]]
    doc = fitz.open(pdf)
    for p in pages:
        pix = doc[p].get_pixmap(dpi=110)
        out = f"/tmp/qa_{pdf.split('/')[-1].replace('.pdf', '')}_p{p}.png"
        pix.save(out)
        print(out)
    doc.close()


if __name__ == "__main__":
    main()
