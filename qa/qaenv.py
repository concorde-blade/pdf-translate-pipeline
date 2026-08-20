"""Shared path/config for the QA scripts.

Every QA tool reads its locations from the environment so the repo stays
portable. Defaults assume the QA tool is run from the directory that holds
the chapter data; override via env vars.

Env vars:
  TRANS_DIR  dir with chN_blocks.json / chN_translations.jsonl   (default: ".")
  OUT_DIR    dir with the built output PDFs                      (default: ".")
  OUT_PAT    output filename pattern, .format(n) for chapter n
             (default: "模拟基础（第{0}章）.pdf")
  SRC_MAP    JSON object {"1": "/path/src1.pdf", ...} for the
             source chapter PDFs (img_* tools only)
"""
import json
import os


def trans_dir():
    return os.environ.get("TRANS_DIR", ".")


def out_dir():
    return os.environ.get("OUT_DIR", ".")


def out_pdf(n):
    pat = os.environ.get("OUT_PAT", "模拟基础（第{0}章）.pdf")
    return os.path.join(out_dir(), pat.format(n))


def src_pdf(n):
    raw = os.environ.get("SRC_MAP")
    if raw:
        m = {int(k): v for k, v in json.loads(raw).items()}
        return m.get(int(n))
    return None


def n_chapters():
    return int(os.environ.get("N_CH", "7"))
