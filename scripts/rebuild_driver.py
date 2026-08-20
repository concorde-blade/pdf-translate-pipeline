"""Batch-rebuild all chapters in one go (zsh loops are flaky; run this).

Uses the same env conventions as the qa/ tools:
  TRANS_DIR   dir with chN_blocks.json / chN_translations.jsonl   (default ".")
  OUT_DIR     dir to write the output PDFs into                  (default ".")
  OUT_PAT     output filename pattern, .format(n)                (default 模拟基础（第{0}章）.pdf)
  SRC_MAP     JSON object {"1": "/path/src1.pdf", ...}           (required)
  N_CH        number of chapters                                 (default 7)

Example:
  SRC_MAP='{"1":"/src/1.pdf","2":"/src/2.pdf"}' OUT_DIR=../out \
  python3 scripts/rebuild_driver.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "qa"))
import qaenv  # noqa: E402

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINE = os.path.join(BASE, "pipeline.py")


def main():
    for i in range(1, qaenv.n_chapters() + 1):
        src = qaenv.src_pdf(i)
        if not src:
            print(f"ch{i}: SKIP — no source PDF in SRC_MAP")
            continue
        r = subprocess.run(
            [sys.executable, PIPELINE, "build", src, qaenv.out_pdf(i),
             "--blocks", f"ch{i}_blocks.json",
             "--trans", f"ch{i}_translations.jsonl",
             "--report", f"/tmp/ov_frag_{i}.json"],
            capture_output=True, text=True, cwd=qaenv.trans_dir(),
        )
        line = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-200:]
        print(f"ch{i} rc={r.returncode} :: {line}")


if __name__ == "__main__":
    main()
