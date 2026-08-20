#!/usr/bin/env python3
"""Merge per-slice translation batch files (trans_out/chN_pM_bK.jsonl) into
chN_translations.jsonl and verify id coverage against chN_blocks.json."""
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
                        print(f"ch{ch}: BAD JSON line {i+1} in {f}: {line[:60]}")
                        all_ok = False
                        continue
                    if obj.get("id") in need:
                        if obj["id"] in have:
                            print(f"ch{ch}: duplicate id {obj['id']} in {f}")
                            all_ok = False
                        have[obj["id"]] = obj.get("text", "")
        missing = need - set(have)
        extra = set(have) - need
        if missing or extra:
            all_ok = False
            print(f"ch{ch}: MISSING {len(missing)} {sorted(missing)[:10]}  EXTRA {len(extra)} {sorted(extra)[:10]}")
        else:
            print(f"ch{ch}: complete {len(have)}/{len(need)}")
        with open(f"{BASE}/ch{ch}_translations.jsonl", "w", encoding="utf-8") as out:
            for b in blocks:
                if b["kind"] != "translate":
                    continue
                if b["id"] in have:
                    out.write(json.dumps({"id": b["id"], "text": have[b["id"]]},
                                         ensure_ascii=False) + "\n")
    print("ALL OK" if all_ok else "INCOMPLETE")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
