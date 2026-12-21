# -*- coding: utf-8 -*-
"""主体打分：跟踪只做候选，"谁是主体"用可解释的分数决定。

为什么不用 ByteTrack 直接选最大框：实测会选到路边停放的车。
跟踪器解决的是"同一个东西跨帧别丢"，解决不了"谁是被拍的那辆"。

打分（0-1）：
  0.4 × track 覆盖时长占比
  0.3 × 框面积中位数（归一化到画面面积）
  0.3 × 标题文本相似度（有 embedding API 才算；没有就把前两项归一化到 0.7）

其余 track 不丢弃，输出成 background 提示（帧号 + 方位 + 面积占比），
让模型知道"旁边还有车，但不要判它"。
"""
from __future__ import annotations

import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tracker as TRK  # noqa: E402


def _pos(cx, W):
    if cx < W * 0.33:
        return "左侧"
    if cx > W * 0.67:
        return "右侧"
    return "中部"


def _area_pct(box, W, H):
    return max(0.0, (box[2] - box[0]) * (box[3] - box[1])) / float(W * H) * 100


def score_tracks(paths, brand_hint: str = "", embed=None) -> list:
    """返回按分数排序的 track 列表，每项带 score / 分项 / 方位。"""
    from PIL import Image
    W, H = Image.open(paths[0]).size
    total = max(1, len(paths))
    tracks = TRK.track(paths)
    out = []
    for t in tracks:
        dur = len(t["frames"]) / float(total)
        areas = [max(0.0, (b[2] - b[0]) * (b[3] - b[1])) for b in t["boxes"]]
        med = statistics.median(areas) if areas else 0.0
        area_n = float(min(1.0, med / (W * H) / 0.25))  # 占画面 25% 记满分
        boxes = t["boxes"]
        cx = sum((b[0] + b[2]) / 2 for b in boxes) / len(boxes)
        cy = sum((b[1] + b[3]) / 2 for b in boxes) / len(boxes)
        text = None
        if embed is not None and brand_hint:
            try:
                text = float(embed(paths[t["frames"][len(t["frames"]) // 2] - 1], boxes[len(boxes) // 2], brand_hint))
                text = max(0.0, min(1.0, text))
            except Exception:
                text = None
        if text is None:
            score = (0.4 * dur + 0.3 * area_n) / 0.7
        else:
            score = 0.4 * dur + 0.3 * area_n + 0.3 * text
        out.append({
            "frames": [int(x) for x in t["frames"]],
            "boxes": [[float(v) for v in b] for b in boxes],
            "dur": round(float(dur), 3),
            "area_pct": round(float(med) / (W * H) * 100, 2),
            "text_sim": (float(text) if text is not None else None),
            "pos": _pos(cx, W), "center": (round(cx / W, 3), round(cy / H, 3)),
            "W": W, "H": H, "score": round(float(score), 4),
        })
    out.sort(key=lambda x: -x["score"])
    return out


def describe_others(subject: dict, tracks: list, max_per_frame: int = 2) -> str:
    """生成"其他车辆（忽略）"提示。只含像素信息：帧号、方位、面积。"""
    if not subject:
        return ""
    subj_frames = set(subject["frames"])
    lines = []
    for tr in tracks:
        if tr is subject:
            continue
        for i, f in enumerate(tr["frames"]):
            if f in subj_frames:
                continue
            box = tr["boxes"][i]
            lines.append((f, tr["pos"], _area_pct(box, tr.get("W", 1000), tr.get("H", 1000))))
    # 按帧聚合，最多 max_per_frame 条/帧
    by_frame = {}
    for f, pos, a in lines:
        by_frame.setdefault(f, []).append((pos, a))
    parts = []
    for f in sorted(by_frame)[:12]:
        items = sorted(by_frame[f], key=lambda x: -x[1])[:max_per_frame]
        parts.append("第%d帧 %s" % (f, "、".join("%s(约%.0f%%)" % (p, a) for p, a in items)))
    if not parts:
        return ""
    return "画面里还有其他车辆（已标记为忽略，禁止对它们输出任何判定）：" + "；".join(parts)


def analyze(paths, brand_hint: str = "", embed=None, groups=None) -> dict:
    """返回 {subject, tracks, hint, ignore_text, groups}。

    groups: 两遍式抽帧给的连续帧区间，按窗内做跟踪；不与别的窗串。
    """
    groups = groups or [[0, len(paths)]]
    found = []
    for a, b in groups:
        sub = paths[a:b]
        if len(sub) < 3:
            continue
        tracks = score_tracks(sub, brand_hint, embed)
        if not tracks:
            continue
        best = tracks[0]
        if len(best["frames"]) < max(2, len(sub) // 2):
            continue
        found.append({"a": a, "b": b, "best": best, "tracks": tracks})
    if not found:
        return {"subject": None, "tracks": [], "hint": "", "ignore_text": "", "groups": groups}

    primary = max(found, key=lambda r: r["best"]["score"])
    best = dict(primary["best"])
    best["frames"] = [f + primary["a"] for f in primary["best"]["frames"]]
    frames = best["frames"]
    span = "%d-%d" % (frames[0], frames[-1]) if len(frames) > 1 else str(frames[0])
    hint = "持续出现在第 %s 帧、位于画面%s的那辆车（窗内覆盖 %.0f%% 帧）" % (
        span, best["pos"], primary["best"]["dur"] * 100)
    ignore = describe_others(primary["best"], primary["tracks"])
    extra = len(found) - 1
    if extra > 0:
        ignore = (ignore + "；" if ignore else "") + "另有 %d 个候选窗只作场景参考，不对窗内其他车判定" % extra
    best.pop("W", None)
    best.pop("H", None)
    return {"subject": best, "tracks": primary["tracks"], "hint": hint,
            "ignore_text": ignore, "groups": groups}
