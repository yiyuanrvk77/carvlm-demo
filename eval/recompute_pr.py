# -*- coding: utf-8 -*-
"""用 _v3_37_main_cells.json（对外 v3 三跑最终输出）+ 当前金标重算指标。

口径（与文档一致，显式可复现）：
  P/R 用 **presence** 口径（有违规 / 无违规），不用类型严格匹配；
  正例分母：金标「有·X」且 对外判定 != 未计入P/R（含「剔除（人工不可辨识）」）；
  敏感性 R：从上一条里再去掉「剔除（人工不可辨识）」，即只在人工能辨识品牌的样本上算；
  类型一致率：只统计「金标有类型 且 对外判定也有类型」的样本，比较两者类型是否相同。
"""
from __future__ import annotations

import io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_lab(text):
    out = {}
    for line in str(text or "").split("\n"):
        i = line.find("：")
        if i > 0:
            out[line[:i].strip()] = line[i + 1:].strip()
    return out


def no_visual_ids():
    """从 _media_audit_37.json 读「没有可用画面」的样本（纯文字帖/占位封面）。"""
    p = os.path.join(ROOT, "_media_audit_37.json")
    if not os.path.exists(p):
        return set()
    rows = json.load(io.open(p, encoding="utf-8"))
    return {x["id"] for x in rows if x.get("visual") is False}


def compute(gold_map=None, exclude_no_visual=False):
    cells = json.load(io.open(os.path.join(ROOT, "_v3_37_main_cells.json"), encoding="utf-8"))
    hdr = cells[0]
    i_id = hdr.index("用例")
    i_lab = hdr.index("人工标注")
    i_out = hdr.index("对外判定（v3三跑）")
    skip = no_visual_ids() if exclude_no_visual else set()
    tp = fp = fn = tn = 0
    sens_tp = sens_fn = 0
    typed = typed_ok = 0
    rows = []
    for r in cells[1:]:
        cid = str(r[i_id]).strip()
        lab = parse_lab(r[i_lab])
        g = (gold_map or {}).get(cid) or lab.get("行为/类型") or ""
        out = str(r[i_out] or "").strip()
        denom = lab.get("违规召回分母") or ""
        if out == "未计入P/R":
            continue
        if cid in skip:
            continue
        out_has = out.startswith("有·")
        if g.startswith("有·"):
            if out_has:
                tp += 1; verdict = "TP"
            else:
                fn += 1; verdict = "FN"
            if "剔除" not in denom:
                if out_has:
                    sens_tp += 1
                else:
                    sens_fn += 1
            g_type = g.split("·", 1)[1]
            if out_has:
                typed += 1
                if out.split("·", 1)[1] == g_type:
                    typed_ok += 1
        elif g == "无":
            if out_has:
                fp += 1; verdict = "FP"
            else:
                tn += 1; verdict = "TN"
        else:
            continue
        rows.append({"id": cid, "gold": g, "out": out, "verdict": verdict})
    p = 100.0 * tp / (tp + fp) if (tp + fp) else None
    rec = 100.0 * tp / (tp + fn) if (tp + fn) else None
    srec = 100.0 * sens_tp / (sens_tp + sens_fn) if (sens_tp + sens_fn) else None
    tacc = 100.0 * typed_ok / typed if typed else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(p, 1) if p is not None else None,
            "recall": round(rec, 1) if rec is not None else None,
            "sensitivity_recall": round(srec, 1) if srec is not None else None,
            "type_agreement": round(tacc, 1) if tacc is not None else None,
            "type_agreement_n": typed, "typed_ok": typed_ok,
            "denom_pos": tp + fn, "denom_neg": fp + tn, "rows": rows}


def main():
    old = compute()
    merged = {r["id"]: r for r in json.load(io.open(os.path.join(ROOT, "_merged37_v2.json"), encoding="utf-8"))}
    new = compute({k: (v.get("人工行为类型") or "").strip() for k, v in merged.items()})
    new_nv = compute({k: (v.get("人工行为类型") or "").strip() for k, v in merged.items()},
                     exclude_no_visual=True)
    keys = ("tp", "fp", "fn", "tn", "precision", "recall", "sensitivity_recall",
            "type_agreement", "type_agreement_n")
    print("旧金标  ", {k: old[k] for k in keys})
    print("复核之后", {k: new[k] for k in keys})
    print("剔除无可用画面后", {k: new_nv[k] for k in keys})
    old_by = {r["id"]: r for r in old["rows"]}
    for r in new["rows"]:
        o = old_by.get(r["id"])
        if o != r:
            print("  变化 %s: gold %s -> %s, 判定 %s -> %s" % (r["id"], o["gold"], r["gold"],
                                                            o["verdict"], r["verdict"]))
    json.dump({"old": old, "new": new}, io.open(os.path.join(ROOT, "_pr_after_gold_fix.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("written _pr_after_gold_fix.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
