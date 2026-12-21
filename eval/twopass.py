# -*- coding: utf-8 -*-
"""两遍式抽帧：粗扫定位事件窗，再对候选窗 3fps 细看。

为什么需要：1fps 下 60s 只有 60 帧，一个 2-3s 的闯红灯/加塞最多落 2-3 帧，
还常常错过判决时刻。正确做法是先找"哪几秒在动"，再对那几秒加密。

流程：
  1) 6fps / 128x72 灰度解码，算帧差 + 直方图切换分数；
  2) 取运动峰值（局部极大 + 时间 NMS），每个峰 ±(0.8s, 1.6s) 建候选窗；
  3) 合并重叠窗，按峰值强度排序，取前 N 个；
  4) 每个窗 ffmpeg 一次抽 3fps × 6 帧（覆盖约 2s），另补 2 帧全景锚点。

只用 ffmpeg + numpy，纯 CPU；不依赖 PySceneDetect（阈值逻辑自己实现，少一个依赖）。
"""
from __future__ import annotations

import os
import subprocess

import numpy as np

from frames import ffmpeg_exe

GW, GH = 128, 72


def _gray_stream(path: str, fps: float = 6.0, max_sec: float = 95.0, start_s: float = 0.0):
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", "%.2f" % start_s,
           "-t", "%.2f" % max_sec,
           "-i", path, "-vf", "fps=%s,scale=%d:%d" % (fps, GW, GH),
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = GW * GH
    out = []
    try:
        while True:
            buf = p.stdout.read(n)
            if not buf or len(buf) < n:
                break
            out.append(np.frombuffer(buf, dtype=np.uint8).reshape(GH, GW))
    finally:
        p.stdout.close()
        p.wait()
    return out, fps


def _hist(gray: np.ndarray, bins: int = 16) -> np.ndarray:
    h, _ = np.histogram(gray, bins=bins, range=(0, 256))
    s = h.sum()
    return h / s if s else h


def scan(path: str, fps: float = 6.0, max_sec: float = 95.0, start_s: float = 0.0) -> dict:
    """返回 {diffs, cuts, fps, frames}，diffs[i] 对应第 i 帧与第 i-1 帧。

    start_s > 0 表示只扫 start_s 之后的那一段（长视频分块用），返回的时间仍是相对本段开头。
    """
    frames, fps = _gray_stream(path, fps, max_sec, start_s)
    diffs, cuts = [], []
    prev = None
    for g in frames:
        if prev is None:
            diffs.append(0.0)
            prev = g
            continue
        diffs.append(float(np.mean(np.abs(g.astype(np.int16) - prev.astype(np.int16)))) / 255.0)
        cuts.append(float(0.5 * np.abs(_hist(g) - _hist(prev)).sum()))
        prev = g
    # cuts 比 frames 少一个，补 0 对齐
    cuts = [0.0] + cuts
    return {"diffs": diffs, "cuts": cuts, "fps": fps, "n": len(frames)}


def _smooth(a, k: int = 3):
    if len(a) < k:
        return list(a)
    out = []
    for i in range(len(a)):
        lo, hi = max(0, i - k // 2), min(len(a), i + k // 2 + 1)
        out.append(sum(a[lo:hi]) / (hi - lo))
    return out


def peaks(metrics: dict, top_k: int = 6, min_gap_s: float = 2.0, thr: float = 0.02):
    """运动峰值：局部极大 + 时间 NMS。返回 [(t, score)]，score 高到低。"""
    fps = metrics["fps"]
    diffs = _smooth(metrics["diffs"])
    cuts = _smooth(metrics["cuts"])
    score = [0.7 * d + 0.3 * c for d, c in zip(diffs, cuts)]
    # 局部极大
    cand = []
    for i in range(1, len(score) - 1):
        if score[i] >= score[i - 1] and score[i] >= score[i + 1] and score[i] > thr:
            cand.append((i / fps, score[i]))
    cand.sort(key=lambda x: -x[1])
    picked = []
    for t, s in cand:
        if all(abs(t - p[0]) >= min_gap_s for p in picked):
            picked.append((t, s))
        if len(picked) >= top_k:
            break
    return picked


def plan_windows(path: str, duration_s: float, max_windows: int = 3,
                 pre: float = 0.8, post: float = 1.6, top_k: int = 6) -> dict:
    """切窗：返回 {windows:[{start,end,peak,score}], metrics, scan_s}。"""
    import time
    t0 = time.time()
    m = scan(path, max_sec=min(95.0, duration_s + 1))
    ps = peaks(m, top_k=top_k)
    wins = []
    for t, s in ps:
        start = max(0.0, t - pre)
        end = min(duration_s, t + post)
        if end - start < 0.6:
            continue
        wins.append({"start": round(start, 2), "end": round(end, 2), "peak": round(t, 2), "score": round(s, 4)})
    # 合并重叠
    wins.sort(key=lambda w: w["start"])
    merged = []
    for w in wins:
        if merged and w["start"] <= merged[-1]["end"] + 0.4:
            merged[-1]["end"] = max(merged[-1]["end"], w["end"])
            merged[-1]["score"] = max(merged[-1]["score"], w["score"])
        else:
            merged.append(dict(w))
    merged.sort(key=lambda w: -w["score"])
    merged = merged[:max_windows]
    merged.sort(key=lambda w: w["start"])
    return {"windows": merged, "metrics": {"n": m["n"], "fps": m["fps"]},
            "scan_s": round(time.time() - t0, 2), "peaks": len(ps)}


def extract_window(path: str, start: float, end: float, workdir: str,
                   fps: float = 3.0, width: int = 768, tag: str = "w", max_frames: int = 0) -> list:
    """一个窗一次 ffmpeg 抽 fps 帧，返回 [(t, path)]。"""
    import shutil
    if os.path.isdir(workdir):
        shutil.rmtree(workdir, ignore_errors=True)
    os.makedirs(workdir, exist_ok=True)
    dur = max(0.4, end - start)
    pattern = os.path.join(workdir, tag + "_%03d.jpg")
    subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", "%.2f" % start, "-t", "%.2f" % dur, "-i", path,
                    "-vf", "fps=%s,scale=%d:-2" % (fps, width), "-q:v", "3"]
                   + (["-frames:v", str(max_frames)] if max_frames else [])
                   + [pattern],
                   check=True, capture_output=True)
    files = sorted(f for f in os.listdir(workdir) if f.startswith(tag + "_"))
    step = 1.0 / fps
    return [(round(start + i * step, 2), os.path.join(workdir, f)) for i, f in enumerate(files)]


def build(path: str, duration_s: float, workdir: str, max_windows: int = 3,
          fine_fps: float = 3.0, per_window: int = 6, width: int = 768,
          context: int = 2, max_frames: int = 0) -> dict:
    """两遍式抽帧主入口。返回 {frames:[(t,path)], windows, plan_s, extract_s}。"""
    import time
    plan = plan_windows(path, duration_s, max_windows=max_windows)
    return _extract_plan(path, duration_s, workdir, plan, fine_fps, per_window, width, context, max_frames)


def long_plan(path: str, duration_s: float, chunk_s: float = 90.0,
              max_windows: int = 3, top_k: int = 6) -> dict:
    """长视频（>90s）分块扫运动峰值：返回 {windows, chunks, scan_s}。

    整段扫会漏掉 90s 之后的事件（原来直接判 too_long，白丢样本），
    这里按 chunk_s 切块分别扫，再全局按峰值强度取前 max_windows 个窗。
    """
    import math
    import time
    t0 = time.time()
    n = max(1, int(math.ceil(duration_s / chunk_s)))
    raw = []
    for c in range(n):
        start = c * chunk_s
        length = min(chunk_s, duration_s - start)
        if length < 2.0:
            continue
        m = scan(path, max_sec=length, start_s=start)
        for t_rel, s in peaks(m, top_k=top_k):
            t = start + t_rel
            w_start = max(start, t - 0.8)
            w_end = min(start + length, t + 1.6)
            if w_end - w_start < 0.6:
                continue
            raw.append({"start": round(w_start, 2), "end": round(w_end, 2),
                        "peak": round(t, 2), "score": round(s, 4)})
    wins = _merge_windows(raw, max_windows)
    return {"windows": wins, "chunks": n, "scan_s": round(time.time() - t0, 2)}


def _merge_windows(wins: list, max_windows: int, gap: float = 0.4) -> list:
    """重叠窗合并 → 按峰值强度取前 N → 按时间排序。"""
    wins = sorted(wins, key=lambda w: w["start"])
    merged = []
    for w in wins:
        if merged and w["start"] <= merged[-1]["end"] + gap:
            merged[-1]["end"] = max(merged[-1]["end"], w["end"])
            merged[-1]["score"] = max(merged[-1]["score"], w["score"])
        else:
            merged.append(dict(w))
    merged.sort(key=lambda w: -w["score"])
    merged = merged[:max_windows]
    merged.sort(key=lambda w: w["start"])
    return merged


def build_long(path: str, duration_s: float, workdir: str, chunk_s: float = 90.0,
               max_windows: int = 3, fine_fps: float = 3.0, per_window: int = 6,
               width: int = 768, context: int = 2, max_frames: int = 0) -> dict:
    """长视频切片 + 两遍式：分块扫描后，对全片最强的几个事件窗做 3fps 细看。"""
    plan = long_plan(path, duration_s, chunk_s=chunk_s, max_windows=max_windows)
    out = _extract_plan(path, duration_s, workdir, plan, fine_fps, per_window, width, context, max_frames)
    out["chunks"] = plan["chunks"]
    return out


def _extract_plan(path: str, duration_s: float, workdir: str, plan: dict,
                  fine_fps: float, per_window: int, width: int, context: int,
                  max_frames: int) -> dict:
    import time
    t0 = time.time()
    frames = []
    for k, w in enumerate(plan["windows"]):
        got = extract_window(path, w["start"], w["end"], os.path.join(workdir, "w%02d" % k),
                             fps=fine_fps, width=width, tag="f%02d" % k, max_frames=per_window)
        frames.extend(got[:per_window])
    if context and duration_s > 6:
        from frames import extract_hires
        anchors = [duration_s * 0.1, duration_s * 0.9][:context]
        anchors = [a for a in anchors
                   if not any(w["start"] - 0.05 <= a <= w["end"] + 0.05 for w in plan["windows"])]
        if anchors:
            frames.extend(extract_hires(path, anchors, os.path.join(workdir, "ctx"), width=width))
    frames.sort(key=lambda x: x[0])
    dedup = []
    for t, pth in frames:
        if not dedup or t - dedup[-1][0] >= 0.25:
            dedup.append((t, pth))
    if max_frames and len(dedup) > max_frames:
        step = len(dedup) / float(max_frames)
        keep = sorted({min(len(dedup) - 1, int(i * step)) for i in range(max_frames)})
        dedup = [dedup[i] for i in keep]
    groups = []
    for w in plan["windows"]:
        idx = [i for i, (t, _) in enumerate(dedup) if w["start"] - 0.05 <= t <= w["end"] + 0.05]
        if len(idx) >= 3 and idx == list(range(idx[0], idx[-1] + 1)):
            groups.append([idx[0], idx[-1] + 1])
    return {"frames": dedup, "windows": plan["windows"], "groups": groups,
            "plan_s": plan.get("scan_s"), "extract_s": round(time.time() - t0, 2)}

