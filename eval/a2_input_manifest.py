# -*- coding: utf-8 -*-
"""A2 两臂输入清单：A=全景 12 帧；B=同一全景 + 争议窗口成对 crop。

输入：
  eval/a2_windows_20261230.json        A2 触发窗口（本地派生，已脱敏）
  eval/maas_snapshot_45_20261230.json  45 条只读 MaaS 快照
  eval/results_sum45_v3/results.jsonl  已选 12 帧文件名（若存在）
  eval/results_sum45_v11_frame_refs/results.jsonl  15 smoke 的 frame_refs / subject_crop

输出（均 gitignore）：
  eval/a2_inputs_A.jsonl
  eval/a2_inputs_B.jsonl
  eval/a2_manifest_summary.json

不调用模型、不生成 crop；缺 crop 的 pair 明确标 needs_generation，绝不伪造。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WINDOWS = os.path.join(HERE, "a2_windows_20261230.json")
SNAPSHOT = os.path.join(HERE, "maas_snapshot_45_20261230.json")
SUMV3 = os.path.join(HERE, "results_sum45_v3", "results.jsonl")
V11 = os.path.join(HERE, "results_sum45_v11_frame_refs", "results.jsonl")
OUT_A = os.path.join(HERE, "a2_inputs_A.jsonl")
OUT_B = os.path.join(HERE, "a2_inputs_B.jsonl")
OUT_S = os.path.join(HERE, "a2_manifest_summary.json")
CANDIDATES = os.path.join(HERE, "a2_crop_candidates_20261230.json")
MAX_CROP_PAIRS = 2  # 32k 保守基线下，2 张 crop ≈ 34.7k，仍在 35k 内；3 张需先裁证据包


def load_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def source_rows():
    out = {}
    if os.path.exists(SUMV3):
        for row in load_jsonl(SUMV3):
            out.setdefault(row["id"], {})["sum45_v3"] = row
    if os.path.exists(V11):
        for row in load_jsonl(V11):
            out.setdefault(row["id"], {})["v11"] = row
    return out


def frame_dir(case_id):
    best = None
    for d in sorted(glob.glob(os.path.join(HERE, "results*", "frames", case_id))):
        files = sorted(glob.glob(os.path.join(d, "m_*.jpg")))
        if files and (best is None or len(files) > len(best[1])):
            best = (d, files)
    return best


def file_index(name):
    m = re.search(r"m_(\d+)\.jpg$", os.path.basename(name))
    return int(m.group(1)) if m else None


def selected_files(case_id, rows):
    row = (rows.get(case_id) or {}).get("sum45_v3") or {}
    names = row.get("frame_files") or []
    found = frame_dir(case_id)
    if not found:
        return [], None
    d, files = found
    if names:
        picked = [os.path.join(d, n) for n in names if os.path.exists(os.path.join(d, n))]
        if picked:
            return picked, d
    return files[:12], d


def frame_refs(rows, case_id):
    row = (rows.get(case_id) or {}).get("v11") or {}
    pack = row.get("event_pack") or {}
    out = {}
    for ref in ((pack.get("engineering") or {}).get("frame_refs") or []):
        try:
            out[int(ref["frame_index"])] = float(ref.get("time_s") or 0)
        except (TypeError, ValueError):
            continue
    return out


def crop_candidates(rows, case_id):
    out = []
    row = (rows.get(case_id) or {}).get("v11") or {}
    crop = ((row.get("event_pack") or {}).get("engineering") or {}).get("subject_crop") or {}
    if crop.get("used") and crop.get("path"):
        p = os.path.join(ROOT, crop["path"])
        if os.path.exists(p):
            out.append({"path": p, "frame_index": crop.get("frame_index"), "track_id": crop.get("track_id"), "bbox": crop.get("bbox"), "status": "ready"})
    for d in sorted(glob.glob(os.path.join(HERE, "results*", "frames", case_id, "subject_crop", "*.jpg"))):
        idx = None
        m = re.search(r"_(\d+)\.jpg$", os.path.basename(d))
        if m:
            idx = int(m.group(1))
        if not any(x["path"] == d for x in out):
            out.append({"path": d, "frame_index": idx, "track_id": None, "bbox": None, "status": "ready"})
    if os.path.exists(CANDIDATES):
        with open(CANDIDATES, encoding="utf-8-sig") as f:
            data = json.load(f)
        for item in (data.get("crops") or {}).values():
            status = item.get("status")
            if item.get("case_id") != case_id or status not in ("candidate_needs_review", "ready", "rejected") or not item.get("crop_path"):
                continue
            p = os.path.join(ROOT, item["crop_path"])
            if not os.path.exists(p):
                continue
            if not any(x["path"] == p for x in out):
                out.append({"path": p, "frame_index": item.get("frame_index"), "subject_label": item.get("subject_label"),
                            "track_id": None, "bbox": item.get("selected_box"), "status": status,
                            "score": item.get("selected_score"), "review": item.get("review")})
    return out


GENERIC_SUBJECTS = {"该车辆", "该车", "此车", "这辆车", "本车", "拍摄车辆", "拍摄车", "unknown_subject"}


def subject_key(label):
    raw = str(label or "").strip()
    paren = re.search(r"[（(]([^）)]{1,20})[）)]", raw)
    brand = paren.group(1) if paren else ""
    s = re.sub(r"[（(].*?[）)]", "", raw)
    s = re.sub(r"^(画面左侧|画面右侧|画面中央|左侧|右侧|前方|后方|远处|中间|中央)", "", s)
    s = re.sub(r"(SUV|MPV|轿车|越野车|面包车|乘用车|三厢车|两厢车|小型汽车|大型汽车|新能源车|纯电车|车辆)", "", s)
    s = s.replace("L系列", "").replace("银灰色", "银色")
    s = re.sub(r"\s+", "", s)
    if brand and brand not in s:
        s += brand
    return s or raw


def dedupe_subjects(labels):
    items = []
    for label in labels:
        raw = str(label or "").strip()
        if raw:
            items.append((raw, subject_key(raw)))
    specific = [x for x in items if x[0] not in GENERIC_SUBJECTS and x[1] not in GENERIC_SUBJECTS]
    if specific:
        items = specific
    out = []
    for raw, key in items:
        merged = False
        for i, (raw2, key2) in enumerate(out):
            if key == key2 or key in key2:
                merged = True
                break
            if key2 in key:
                out[i] = (raw, key)
                merged = True
                break
        if not merged:
            out.append((raw, key))
    return [x[0] for x in out]

def crop_pair_fields(crop):
    """把候选 crop 转成 B 臂 pair 字段；rejected 只留审计信息，绝不带 crop_path。"""
    if not crop:
        return {"crop_path": None, "crop_status": "needs_generation", "track_id": None, "bbox": None}
    review = crop.get("review") if isinstance(crop.get("review"), dict) else None
    if crop.get("status") == "rejected":
        fields = {"crop_path": None, "crop_status": "rejected", "track_id": None, "bbox": None}
        if review:
            fields["crop_review"] = review
        return fields
    fields = {
        "crop_path": os.path.relpath(crop["path"], ROOT),
        "crop_status": crop.get("status") or "ready",
        "track_id": crop.get("track_id"),
        "bbox": crop.get("bbox"),
    }
    if review:
        fields["crop_review"] = review
    return fields

def build_case(case_id, spec, snapshot, rows):
    found = frame_dir(case_id)
    if not found:
        return {"case_id": case_id, "panorama": [], "pairs": [], "error": "no_frames"}
    d, all_files = found
    ret = list((snapshot.get("cases") or {}).get(case_id, {}).get("returned_frame_indices") or [])
    path_by_frame = {}
    for p in all_files:
        fi = file_index(p)
        if fi is not None and fi < len(ret):
            path_by_frame[ret[fi]] = p
    files, d2 = selected_files(case_id, rows)
    refs = frame_refs(rows, case_id)
    def time_for(frame_index):
        ts = refs.get(frame_index)
        if ts is not None:
            return ts
        for fact in ((snapshot.get("cases") or {}).get(case_id, {}).get("timeline") or []):
            if fact.get("frame") == frame_index and fact.get("time_s") is not None:
                return fact.get("time_s")
        return None
    panorama = []
    for p in files:
        fi = file_index(p)
        frame_index = ret[fi] if fi is not None and fi < len(ret) else None
        panorama.append({"frame_index": frame_index, "time_s": time_for(frame_index), "path": os.path.relpath(p, ROOT), "ready": True})
    # 争议窗口帧必须进入全景集；若不在已选 12 帧内，用同视频里离它最远的一个非争议帧位替换（A/B 同步）。
    groups = list(spec.get("groups") or [])
    groups.sort(key=lambda g: (0 if str(g.get("verdict") or "").startswith("弱归属") else 1, 0 if len(g.get("subject_candidates") or []) > 1 else 1))
    desired = []
    seen_desired = set()
    for g in groups:
        subjects = dedupe_subjects([x.get("label") for x in (g.get("subject_candidates") or []) if x.get("label")])
        if not subjects:
            subjects = ["unknown_subject"]
        frames = sorted({int(x) for x in (g.get("frames") or []) if x is not None})
        for fi in frames[:2]:
            for subject in subjects[:2]:
                if len(desired) >= MAX_CROP_PAIRS:
                    break
                key = (fi, subject_key(subject))
                if key in seen_desired:
                    continue
                seen_desired.add(key)
                desired.append((fi, g, subject))
            if len(desired) >= 3:
                break
        if len(desired) >= 3:
            break
    desired_frames = {x[0] for x in desired}
    pano_frames = [x.get("frame_index") for x in panorama]
    for fi, _g, _s in desired:
        if fi in pano_frames:
            continue
        candidates = [i for i, x in enumerate(panorama) if x.get("frame_index") not in desired_frames]
        if not candidates:
            continue
        replace_i = max(candidates, key=lambda i: abs((panorama[i].get("frame_index") or 0) - fi))
        p = path_by_frame.get(fi)
        panorama[replace_i] = {"frame_index": fi, "time_s": time_for(fi), "path": os.path.relpath(p, ROOT) if p else None, "ready": bool(p)}
        pano_frames = [x.get("frame_index") for x in panorama]
    panorama.sort(key=lambda x: (x.get("frame_index") is None, x.get("frame_index") or 0))
    crops = crop_candidates(rows, case_id)
    pairs = []
    pano_index = {x["frame_index"] for x in panorama if x.get("frame_index") is not None}
    for fi, g, subject in desired:
        if fi not in pano_index:
            continue
        crop = next((c for c in crops if c.get("frame_index") == fi and (not c.get("subject_label") or subject_key(c.get("subject_label")) == subject_key(subject))), None)
        pano = next(x for x in panorama if x.get("frame_index") == fi)
        pair = {
            "frame_index": fi,
            "signal_type": g.get("signal_type"),
            "signal_display": g.get("display"),
            "subject_label": subject,
            "panorama_path": pano.get("path"),
        }
        pair.update(crop_pair_fields(crop))
        pairs.append(pair)
    return {"case_id": case_id, "panorama": panorama, "pairs": pairs}

def validate(a_rows, b_rows):
    issues = []
    bmap = {x["case_id"]: x for x in b_rows}
    for a in a_rows:
        b = bmap.get(a["case_id"])
        if not b:
            issues.append(a["case_id"] + ": missing B arm")
            continue
        if a["panorama"] != b["panorama"]:
            issues.append(a["case_id"] + ": panorama differs between arms")
        if a.get("pairs"):
            issues.append(a["case_id"] + ": A arm has crop pairs")
        pano = {x.get("frame_index") for x in b["panorama"] if x.get("frame_index") is not None}
        for p in b.get("pairs") or []:
            if p.get("frame_index") not in pano:
                issues.append(a["case_id"] + ": crop frame %s not in panorama" % p.get("frame_index"))
            if p.get("crop_status") == "rejected" and p.get("crop_path"):
                issues.append(a["case_id"] + ": rejected crop still has path")
            if p.get("crop_status") == "ready" and not p.get("crop_path"):
                issues.append(a["case_id"] + ": ready crop missing path")
        if len(b.get("pairs") or []) > MAX_CROP_PAIRS:
            issues.append(a["case_id"] + ": more than %d crop pairs" % MAX_CROP_PAIRS)
    return issues


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--windows", default=WINDOWS)
    ap.add_argument("--snapshot", default=SNAPSHOT)
    args = ap.parse_args(argv)
    with open(args.windows, encoding="utf-8-sig") as f:
        windows = json.load(f)
    with open(args.snapshot, encoding="utf-8-sig") as f:
        snapshot = json.load(f)
    rows = source_rows()
    a_rows = []
    b_rows = []
    skipped = []
    for spec in windows.get("pool") or []:
        cid = spec["id"]
        case = (snapshot.get("cases") or {}).get(cid) or {}
        if not (case.get("channels") or {}).get("media_video"):
            skipped.append({"case_id": cid, "reason": "not_video", "returned_frame_indices": case.get("returned_frame_indices") or []})
            continue
        a = build_case(cid, spec, snapshot, rows)
        b = build_case(cid, spec, snapshot, rows)
        a["pairs"] = []
        a["arm"] = "A"
        b["arm"] = "B"
        a_rows.append(a)
        b_rows.append(b)
    issues = validate(a_rows, b_rows)
    with open(OUT_A, "w", encoding="utf-8") as f:
        for row in a_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with open(OUT_B, "w", encoding="utf-8") as f:
        for row in b_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pool_cases": len(windows.get("pool") or []),
        "eligible_video_cases": len(a_rows),
        "skipped": skipped,
        "panorama_ready": sum(1 for r in a_rows if all(x.get("ready") for x in r.get("panorama") or [])),
        "panorama_missing": sum(1 for r in a_rows for x in (r.get("panorama") or []) if not x.get("ready")),
        "pairs_total": sum(len(r.get("pairs") or []) for r in b_rows),
        "crop_ready": sum(1 for r in b_rows for p in (r.get("pairs") or []) if p.get("crop_status") == "ready"),
        "crop_candidate_needs_review": sum(1 for r in b_rows for p in (r.get("pairs") or []) if p.get("crop_status") == "candidate_needs_review"),
        "crop_rejected": sum(1 for r in b_rows for p in (r.get("pairs") or []) if p.get("crop_status") == "rejected"),
        "crop_needs_generation": sum(1 for r in b_rows for p in (r.get("pairs") or []) if p.get("crop_status") == "needs_generation"),
        "validation_issues": issues,
        "per_case": {r["case_id"]: {
            "panorama": len(r.get("panorama") or []),
            "pairs": len(r.get("pairs") or []),
            "est_extra_tokens": len(r.get("pairs") or []) * 1330,
            "est_B_tokens_conservative": 32000 + len(r.get("pairs") or []) * 1330,
            "within_35k": 32000 + len(r.get("pairs") or []) * 1330 <= 35000,
        } for r in b_rows},
        "budget_ok_cases": sum(1 for r in b_rows if 32000 + len(r.get("pairs") or []) * 1330 <= 35000),
        "over_budget_cases": sum(1 for r in b_rows if 32000 + len(r.get("pairs") or []) * 1330 > 35000),
    }
    with open(OUT_S, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
