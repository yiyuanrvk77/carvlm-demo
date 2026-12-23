# -*- coding: utf-8 -*-
"""标注一致性：Cohen's kappa + 观察一致率 + 分歧清单。

用法：
  python eval/kappa_agreement.py --a 甲.json --b 乙.json --field 人工行为类型
  python eval/kappa_agreement.py --a 甲.json --b 乙.json --field 主体品牌 --field 是否处置

输入：两个 JSON，都是 [{id, <field>: ...}, ...] 或 {id: value} 形态。
输出：每字段的观察一致率、Cohen kappa、分歧明细。

判定门槛（按金处口径）：
  kappa >= 0.6  才允许扩到 112 条；
  kappa <  0.6  先开口径会，把主体车/他车/门店拆分、违规事实边界、unclear 判据收死。
"""
from __future__ import annotations

import argparse, json, sys
from collections import Counter


def load(path: str) -> dict:
    obj = json.load(open(path, encoding="utf-8"))
    if isinstance(obj, dict):
        return {str(k): v for k, v in obj.items()}
    out = {}
    for r in obj:
        rid = str(r.get("id") or r.get("case_id") or r.get("case"))
        out[rid] = r
    return out


def get_field(row, field: str):
    if isinstance(row, dict):
        v = row.get(field)
    else:
        v = row
    if v is None:
        return None
    if isinstance(v, list):
        return "|".join(sorted(str(x).strip() for x in v))
    return str(v).strip()


def cohen_kappa(pairs):
    """pairs: [(a,b)] 已剔除 None。"""
    n = len(pairs)
    if n == 0:
        return None, None, 0
    po = sum(1 for a, b in pairs if a == b) / n
    ca = Counter(a for a, _ in pairs)
    cb = Counter(b for _, b in pairs)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe >= 1.0:
        return po, 1.0, n
    return po, (po - pe) / (1 - pe), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--field", action="append", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    A, B = load(args.a), load(args.b)
    common = sorted(set(A) & set(B))
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    report = {"n_a": len(A), "n_b": len(B), "n_common": len(common),
              "only_a": only_a, "only_b": only_b, "fields": {}}
    for field in args.field:
        pairs, skipped, diffs = [], 0, []
        for cid in common:
            va, vb = get_field(A[cid], field), get_field(B[cid], field)
            if va is None or vb is None or va == "" or vb == "":
                skipped += 1
                continue
            pairs.append((va, vb))
            if va != vb:
                diffs.append({"id": cid, "a": va, "b": vb})
        po, kappa, n = cohen_kappa(pairs)
        report["fields"][field] = {
            "n": n, "skipped": skipped,
            "observed_agreement": round(po, 4) if po is not None else None,
            "cohen_kappa": round(kappa, 4) if kappa is not None else None,
            "pass_0_6": bool(kappa is not None and kappa >= 0.6),
            "disagreements": diffs,
            "label_counts_a": dict(Counter(a for a, _ in pairs)),
            "label_counts_b": dict(Counter(b for _, b in pairs)),
        }
    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if args.out:
        json.dump(report, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    worst = min((v["cohen_kappa"] for v in report["fields"].values() if v["cohen_kappa"] is not None),
                default=None)
    if worst is not None and worst < 0.6:
        print("\n[不通过] 最差 kappa = %.3f < 0.6，先对齐口径再扩样。" % worst)
    elif worst is not None:
        print("\n[通过] 最差 kappa = %.3f >= 0.6，可扩到 112 条。" % worst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
