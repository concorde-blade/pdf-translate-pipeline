"""一条命令批量重建所有章节（zsh 循环不稳定，跑这个）。

与 qa/ 工具相同的环境变量约定:
  TRANS_DIR   存放 chN_blocks.json / chN_translations.jsonl 的目录（默认 "."）
  OUT_DIR     输出 PDF 写入目录（默认 "."）
  OUT_PAT     输出文件名模式，.format(n)（默认 模拟基础（第{0}章）.pdf）
  SRC_MAP     JSON 对象 {"1": "/path/src1.pdf", ...}（必填）
  N_CH        章节数（默认 7）

示例:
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
            print(f"ch{i}: 跳过 —— SRC_MAP 中没有源 PDF")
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
