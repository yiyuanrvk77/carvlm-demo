# -*- coding: utf-8 -*-
"""合并标注页新导出的 JSON 到总表，并打印进度/冲突/仍待裁决。

每批标注的固定动作：
  python eval/merge_labels.py            # 自动取 Downloads 里最新的 cite-*.json
  python eval/merge_labels.py --file x.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402

TOTAL = os.path.join(ROOT, "证据召回-标注-总表-20261221.json")
FIELDS = ("brand_truth", "brand_ok", "act", "cite", "note", "act_type", "decision")


def has_any(v):
    return any(str(v.get(k) or "").strip() for k in FIELDS) or bool(v.get("evidence"))


def load_gold():
    files = [os.path.expanduser("~/Downloads/第五批-21条-金标-20261221-全填.xlsx"),
             os.path.join(ROOT, "第五批-新增13条-金标-20261221.xlsx")]
    files += sorted(glob.glob(os.path.expanduser("~/Downloads/*金标*全填*.xlsx")))
    gold = {}
    for p in dict.fromkeys(files):
        try:
            for k, v in M.load_gold(p).items():
                t = M._norm(v.get("title"))
                if t:
                    gold.setdefault(t, v)
        except Exception:
            continue
    return gold


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="")
    args = ap.parse_args(argv)
    src = args.file
    if not src:
        cands = sorted(glob.glob(os.path.expanduser("~/Downloads/cite-*.json")), key=os.path.getmtime)
        if not cands:
            print("Downloads 里没有 cite-*.json")
            return 2
        src = cands[-1]
    print("读入：%s" % os.path.basename(src))
    total = json.load(open(TOTAL, encoding="utf-8")) if os.path.exists(TOTAL) else {}
    before = set(total)
    d = json.load(open(src, encoding="utf-8"))
    cfg = d.pop("__config", None)
    added = []
    for cid, v in d.items():
        if not has_any(v):
            continue
        if cid not in total:
            added.append(cid)
        cur = total.setdefault(cid, {})
        for k, val in v.items():
            if str(val or "").strip() or isinstance(val, list):
                cur[k] = val
    json.dump(total, open(TOTAL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("合并后已标 %d/182 条（本批新增 %d：%s）" % (len(total), len(added), ", ".join(added) or "无"))
    if cfg:
        print("全局口径：%s" % cfg)
    # 与旧金标比，列出冲突和仍待裁决
    gold = load_gold()
    titles = {}
    try:
        split = json.load(open(os.path.join(ROOT, '回归集-20261221-v2.json'), encoding='utf-8'))
        titles = {str(c["id"]): c.get("title") or "" for c in split["cases"]}
    except Exception:
        pass
    conflicts, pending = [], []
    for cid in sorted(total):
        v = total[cid]
        act = str(v.get("act") or "").strip()
        dec = str(v.get("decision") or "").strip()
        gh = str((gold.get(M._norm(titles.get(cid, ""))) or {}).get("has") or "").strip()
        conf = (act == "有" and gh == "无") or (act == "无" and gh == "有")
        if conf:
            conflicts.append(cid)
            if not dec:
                pending.append(cid)
    print("与旧金标冲突 %d 条，仍未裁决 %d 条 %s" % (len(conflicts), len(pending), pending or ""))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())