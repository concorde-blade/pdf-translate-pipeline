"""QA 脚本共用的路径/配置。

每个 QA 工具都从环境变量读取位置，保证仓库可移植。默认假设
QA 工具在存放章节数据的目录里运行；用环境变量覆盖。

环境变量:
  TRANS_DIR  存放 chN_blocks.json / chN_translations.jsonl 的目录（默认 "."）
  OUT_DIR    存放构建输出 PDF 的目录（默认 "."）
  OUT_PAT    输出文件名模式，.format(n) 代入章号 n
             （默认 "模拟基础（第{0}章）.pdf"）
  SRC_MAP    源章节 PDF 的 JSON 对象 {"1": "/path/src1.pdf", ...}
             （仅 img_* 工具使用）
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
