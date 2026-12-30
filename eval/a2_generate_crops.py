# -*- coding: utf-8 -*-
"""A2 crop 候选生成器：只生成 needs_review 候选，不直接进 B 臂。

策略：
  - 已有 pipeline subject_crop -> ready（不覆盖）；
  - 缺 crop 的 pair：用 YOLOv5n 检测车框，按面积/置信度/主体标签里的颜色与左右位置打分，
    选一个候选框，外扩 18% 后裁图；
  - 无检测框 -> no_detection，不伪造 crop；
  - 所有新裁图状态一律 candidate_needs_review，必须人工/规则复核后才允许 B 臂使用。
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
YOLO_LIB = os.path.join(os.path.dirname(ROOT), ".yolo", "lib")
if os.path.isdir(YOLO_LIB) and YOLO_LIB not in sys.path:
    sys.path.insert(0, YOLO_LIB)
sys.path.insert(0, HERE)
import detector  # noqa: E402
from PIL import Image  # noqa: E402

IN_B = os.path.join(HERE, "a2_inputs_B.jsonl")
OUT_DIR = os.path.join(HERE, "results_a2_crops")
OUT_JSON = os.path.join(HERE, "a2_crop_candidates_20261230.json")

COLORS = ["银灰色", "浅绿色", "深灰色", "白色", "黑色", "灰色", "银色", "蓝色", "红色", "绿色", "黄色", "棕色", "橙色"]
POSITIONS = ["画面左侧", "画面右侧", "画面中央", "左侧", "右侧", "前方", "后方", "中间", "中央"]
COLOR_REF = {
    "白色": (220, 220, 220), "黑色": (35, 35, 35), "灰色": (128, 128, 128), "银色": (175, 175, 175),
    "银灰色": (165, 165, 165), "深灰色": (80, 80, 80), "浅绿色": (180, 220, 180),
    "蓝色": (40, 80, 180), "红色": (180, 40, 40), "绿色": (40, 140, 70), "黄色": (220, 200, 40),
    "棕色": (110, 70, 40), "橙色": (220, 120, 40),
}


def hints_from_label(label):
    text = str(label or "")
    color = next((c for c in COLORS if c in text), "")
    pos = next((p for p in POSITIONS if p in text), "")
    return color, pos


def color_score(rgb, color):
    if not color or color not in COLOR_REF:
        return 0.5
    ref = COLOR_REF[color]
    dist = math.sqrt(sum((float(rgb[i]) - ref[i]) ** 2 for i in range(3))) / 441.67
    return max(0.0, 1.0 - dist * 1.8)


def position_score(cx, cy, W, H, pos):
    if not pos or not W or not H:
        return 0.5
    x = cx / float(W)
    y = cy / float(H)
    if "左" in pos:
        return max(0.0, 1.0 - x / 0.55)
    if "右" in pos:
        return max(0.0, (x - 0.45) / 0.55)
    if "中" in pos or "中央" in pos:
        return max(0.0, 1.0 - abs(x - 0.5) * 2.0)
    if "前" in pos:
        return max(0.0, 1.0 - y)
    if "后" in pos:
        return max(0.0, y)
    return 0.5


def box_mean_rgb(im, box):
    x1, y1, x2, y2 = [int(max(0, v)) for v in box]
    if x2 <= x1 or y2 <= y1:
        return (0, 0, 0)
    c = im.crop((x1, y1, x2, y2)).resize((1, 1))
    r, g, b = c.getpixel((0, 0))
    return (float(r), float(g), float(b))


def rank_boxes(path, boxes, label):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    color, pos = hints_from_label(label)
    areas = [float(max(1.0, (b[2] - b[0]) * (b[3] - b[1]))) for b in boxes]
    max_area = max(areas) if areas else 1.0
    out = []
    for b, area in zip(boxes, areas):
        x1, y1, x2, y2, conf, cls = b
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        rgb = box_mean_rgb(im, (x1, y1, x2, y2))
        score = float(0.45 * (area / max_area) + 0.25 * float(conf) + 0.20 * color_score(rgb, color) + 0.10 * position_score(cx, cy, W, H, pos))
        out.append({"box": [float(x1), float(y1), float(x2), float(y2)], "conf": float(conf), "cls": cls,
                    "area": float(area), "mean_rgb": [round(float(v), 1) for v in rgb], "score": float(round(score, 4))})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out, (W, H), color, pos


def crop_path(case_id, frame_index, label):
    slug = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]+", "_", str(label or "subject"))[:24]
    return os.path.join(OUT_DIR, case_id, "%s_%s.jpg" % (frame_index, slug))


def crop_box(path, box, dst, margin=0.18):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    box2 = (max(0, int(x1 - mx)), max(0, int(y1 - my)), min(W, int(x2 + mx)), min(H, int(y2 + my)))
    if box2[2] - box2[0] < 40 or box2[3] - box2[1] < 40:
        return None
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im.crop(box2).save(dst, quality=92)
    return dst


def carried_pending_review(prev):
    """待定候选重裁时只保留备注，不保留旧决定。"""
    if not isinstance(prev, dict) or prev.get("status") != "candidate_needs_review":
        return None
    review = prev.get("review") if isinstance(prev.get("review"), dict) else {}
    note = review.get("note")
    if not isinstance(note, str) or not note.strip():
        return None
    return {"note": note}


def load_existing(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    crops = data.get("crops") if isinstance(data, dict) else None
    return crops if isinstance(crops, dict) else {}


def main():
    with open(IN_B, encoding="utf-8-sig") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    existing = load_existing(OUT_JSON)
    out = {}
    stats = {"pairs": 0, "already_ready": 0, "already_rejected": 0, "candidate": 0, "no_detection": 0, "invalid": 0}
    for row in rows:
        cid = row["case_id"]
        for pair in row.get("pairs") or []:
            stats["pairs"] += 1
            key = "%s|%s|%s" % (cid, pair.get("frame_index"), pair.get("subject_label"))
            prev = existing.get(key)
            prev_status = prev.get("status") if isinstance(prev, dict) else None
            carried_review = carried_pending_review(prev)
            if pair.get("crop_status") == "ready":
                stats["already_ready"] += 1
                if prev_status == "ready":
                    out[key] = prev
                continue
            if pair.get("crop_status") == "rejected":
                stats["already_rejected"] += 1
                if isinstance(prev, dict):
                    out[key] = prev
                continue
            if prev_status in ("ready", "rejected"):
                stats["already_rejected" if prev_status == "rejected" else "already_ready"] += 1
                out[key] = prev
                continue
            pano_rel = pair.get("panorama_path") or ""
            pano = os.path.join(ROOT, pano_rel) if pano_rel else ""
            if not pano or not os.path.isfile(pano):
                stats["invalid"] += 1
                continue
            try:
                boxes, meta = detector.detect_robust_meta(pano)
            except Exception as e:
                boxes, meta = [], {"error": str(e)[:200]}
            boxes = [b for b in boxes if b[5] in ("car", "bus", "truck")]
            if not boxes:
                record = {
                    "case_id": cid, "frame_index": pair.get("frame_index"), "subject_label": pair.get("subject_label"),
                    "status": "no_detection", "detector_meta": meta,
                }
                if carried_review:
                    record["review"] = carried_review
                out[key] = record
                stats["no_detection"] += 1
                continue
            ranked, (W, H), color, pos = rank_boxes(pano, boxes, pair.get("subject_label"))
            best = ranked[0]
            dst = crop_path(cid, pair.get("frame_index"), pair.get("subject_label"))
            got = crop_box(pano, best["box"], dst)
            if not got:
                stats["invalid"] += 1
                continue
            record = {
                "case_id": cid, "frame_index": pair.get("frame_index"), "subject_label": pair.get("subject_label"),
                "status": "candidate_needs_review", "crop_path": os.path.relpath(got, ROOT),
                "selected_box": best["box"], "selected_score": best["score"],
                "hints": {"color": color, "position": pos}, "detector_meta": meta,
                "top_candidates": ranked[:3], "panorama_path": pair.get("panorama_path"),
                "note": "YOLO 候选裁剪，仅用于复核；未确认前不得进入 B 臂或自动处置。",
            }
            if carried_review:
                record["review"] = carried_review
            out[key] = record
            stats["candidate"] += 1
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"generated_at": datetime.now(timezone.utc).isoformat(), "stats": stats, "crops": out},
                  f, ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
