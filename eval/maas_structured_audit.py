# -*- coding: utf-8 -*-
"""Audit what the MaaS task detail ALREADY provides (ASR / scenes / entities / violations).

Read-only. Answers: does platform ASR exist? does it carry timestamps? are scene frame-ranges
available? does one case already carry multiple brands / per-subject violations?
"""
import collections, json, os, statistics, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.environ.get("MAAS_API_KEY", "").strip()
CACHE = json.load(open(os.path.join(ROOT, "eval", "maas-detail-cache.json"), encoding="utf-8"))
DOWN = set((json.load(open(os.path.join(ROOT, "下架清单-20261221.json"), encoding="utf-8")) or {}).get("ids") or [])

MODEL_PAT = ("L6", "L7", "L8", "L9", "MEGA", "i6", "i8", "i9", "L系列", "理想L系列", "理想MEGA",
             "SU7", "ES6", "ES8", "问界M5", "问界M7", "问界M9", "Model Y", "Model 3", "汉EV", "极氪001")


def fetch(tid):
    req = urllib.request.Request("https://maas.zhiruicx.com/api/v1/tasks/" + tid,
                                 headers={"Authorization": "Bearer " + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def analysis_of(res):
    a = res.get("analysis")
    if isinstance(a, str):
        try: return json.loads(a)
        except Exception: return {}
    return a or {}


def main():
    if not KEY:
        print("缺少 MAAS_API_KEY")
        return 2
    stat = collections.Counter()
    rows = []
    for cid, v in sorted(CACHE.items()):
        if cid in DOWN:
            stat["down_skipped"] += 1
            continue
        tid = v.get("task_id")
        if not tid:
            stat["no_task"] += 1
            continue
        try:
            res = fetch(tid)["data"]["result"]
        except Exception:
            stat["fetch_err"] += 1
            continue
        an = analysis_of(res)
        asr = (res.get("asr_full_text") or "").strip()
        seg = res.get("asr_segments") or []
        scenes = an.get("scenes") or []
        ents = an.get("entities") or {}
        brands = ents.get("brands") if isinstance(ents, dict) else []
        brands = brands or []
        viol = an.get("violations") or []
        tl = an.get("event_timeline") or []
        blob = json.dumps(an, ensure_ascii=False) + " " + asr
        models = sorted({p for p in MODEL_PAT if p in blob})
        subj_viol = [x for x in viol if isinstance(x, dict) and x.get("subject")]
        stat["checked"] += 1
        stat["asr_nonempty" if asr else "asr_empty"] += 1
        stat["asr_seg_nonempty" if seg else "asr_seg_empty"] += 1
        stat["scenes_nonempty" if scenes else "scenes_empty"] += 1
        stat["scene_frame_range" if any((s or {}).get("frame_range") for s in scenes) else "scene_no_range"] += 1
        stat["multi_brand" if len(brands) > 1 else ("one_brand" if brands else "no_brand")] += 1
        stat["has_model_text" if models else "no_model_text"] += 1
        stat["viol_with_subject" if subj_viol else "viol_no_subject"] += 1
        stat["timeline_nonempty" if tl else "timeline_empty"] += 1
        rows.append({"id": cid, "asr_chars": len(asr), "asr_seg": len(seg), "scenes": len(scenes),
                     "brands": len(brands), "model_text": models, "viol": len(viol),
                     "viol_subject": len(subj_viol), "timeline": len(tl),
                     "frame_count": res.get("frame_count")})
    out = {"stat": dict(stat), "rows": rows}
    p = os.path.join(ROOT, "_maas_structured_audit.json")
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(dict(stat), ensure_ascii=False, indent=1))
    n = max(1, stat["checked"])
    print("ASR 有文本 %d/%d = %.1f%%；有分段时间戳 %d/%d = %.1f%%" % (
        stat["asr_nonempty"], n, 100 * stat["asr_nonempty"] / n,
        stat["asr_seg_nonempty"], n, 100 * stat["asr_seg_nonempty"] / n))
    print("scenes 非空 %d/%d；其中带 frame_range %d" % (stat["scenes_nonempty"], n, stat["scene_frame_range"]))
    print("多品牌 %d；单品牌 %d；无品牌 %d" % (stat["multi_brand"], stat["one_brand"], stat["no_brand"]))
    print("型号字命中 %d/%d" % (stat["has_model_text"], n))
    print("violations 带 subject %d/%d" % (stat["viol_with_subject"], n))
    print("event_timeline 非空 %d/%d" % (stat["timeline_nonempty"], n))
    print("ASR 字数 p50 =", statistics.median([r["asr_chars"] for r in rows] or [0]))
    print("written", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
