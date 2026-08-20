#!/usr/bin/env python3
"""把分片译文批处理文件（trans_out/chN_pM_bK.jsonl）合并成
chN_translations.jsonl，并对照 chN_blocks.json 校验编号覆盖。"""
import glob
import json
import sys

BASE = "/Users/concorde/Desktop/translation"


def main():
    all_ok = True
    for ch in range(1, 8):
        blocks = json.load(open(f"{BASE}/ch{ch}_blocks.json"))
        need = {b["id"] for b in blocks if b["kind"] == "translate"}
        have = {}
        for f in sorted(glob.glob(f"{BASE}/trans_out/ch{ch}_p*_b*.jsonl")):
            with open(f, encoding="utf-8") as fh:
                for i, line in enumerate(fh):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        print(f"ch{ch}: 坏 JSON，{f} 第{i+1}行: {line[:60]}")
                        all_ok = False
                        continue
                    if obj.get("id") in need:
                        if obj["id"] in have:
                            print(f"ch{ch}: 编号重复 {obj['id']}，位于 {f}")
                            all_ok = False
                        have[obj["id"]] = obj.get("text", "")
        missing = need - set(have)
        extra = set(have) - need
        if missing or extra:
            all_ok = False
            print(f"ch{ch}: 缺失 {len(missing)} {sorted(missing)[:10]}  多余 {len(extra)} {sorted(extra)[:10]}")
        else:
            print(f"ch{ch}: 完整 {len(have)}/{len(need)}")
        with open(f"{BASE}/ch{ch}_translations.jsonl", "w", encoding="utf-8") as out:
            for b in blocks:
                if b["kind"] != "translate":
                    continue
                if b["id"] in have:
                    out.write(json.dumps({"id": b["id"], "text": have[b["id"]]},
                                         ensure_ascii=False) + "\n")
    print("全部完成" if all_ok else "不完整")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
