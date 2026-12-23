# -*- coding: utf-8 -*-
"""抽帧：先用 1fps 粗抽做运动峰值，再按峰值时刻抽高清帧。"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile

DUR_RE = re.compile(r"Duration: (\d+):(\d+):(\d+\.?\d*)")
RES_RE = re.compile(r"Video: .*?(\d{2,5})x(\d{2,5})")

# 时长 → 送模型帧数。90s 是硬上限，超过直接判 not_applicable。
BUDGET = [(35, 8), (60, 10), (90, 12)]


def ffmpeg_exe() -> str:
    p = os.environ.get("FFMPEG")
    if p and os.path.exists(p):
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def probe(path: str) -> dict:
    out = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = out.stderr or ""
    m = DUR_RE.search(text)
    if not m:
        raise RuntimeError("无法读取视频时长：" + text[-500:])
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    r = RES_RE.search(text)
    return {"duration_s": round(dur, 2),
            "width": int(r.group(1)) if r else None,
            "height": int(r.group(2)) if r else None}


def frame_budget(duration_s: float):
    for max_s, n in BUDGET:
        if duration_s <= max_s:
            return n
    return None  # 超 90s 不处理


def coarse_fps(duration_s: float) -> float:
    """短片段 1fps 够用；超过 35s 降到 0.5fps，解码量直接减半。"""
    return 1.0 if duration_s <= 35 else 0.5


def extract_coarse(path: str, workdir: str, max_sec: float = 95, fps: float = 1.0) -> list:
    """按 fps 粗抽缩略图，返回 [(t, path)]，t 为秒。"""
    os.makedirs(workdir, exist_ok=True)
    subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                    "-t", str(max_sec), "-i", path,
                    "-vf", "fps=%s,scale=256:-2" % fps, "-q:v", "5",
                    os.path.join(workdir, "c_%04d.jpg")],
                   check=True, capture_output=True)
    files = sorted(f for f in os.listdir(workdir) if f.startswith("c_"))
    return [(i, os.path.join(workdir, f)) for i, f in enumerate(files)]


def pick_peaks(coarse: list, budget: int, min_gap_s: float = 1.2, seed=None,
                quality_weight: float = 0.35, coverage_slots: int = 0) -> list:
    """按“帧间运动 + 清晰度”选关键帧，再用均匀采样补齐。

    纯运动峰值会把糊帧/过场帧选进来；quality_weight=0 可退化成旧行为。
    """
    if not coarse:
        return []
    from PIL import Image, ImageChops
    try:
        import cv2
        import numpy as np
    except Exception:
        cv2 = None
    prev, raw = None, []
    for t, p in coarse:
        im = Image.open(p).convert("L").resize((48, 27))
        motion = 0.0
        if prev is not None:
            d = ImageChops.difference(im, prev)
            motion = sum(d.getdata()) / (48 * 27)
        sharp = 0.0
        if cv2 is not None:
            try:
                g = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
                if g is not None:
                    sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
            except Exception:
                sharp = 0.0
        raw.append((t, motion, sharp))
        prev = im
    mm = max([x[1] for x in raw] or [0.0]) or 1.0
    sm = max([x[2] for x in raw] or [0.0]) or 1.0
    scored = [(t, (1.0 - quality_weight) * motion / mm + quality_weight * sharp / sm)
              for t, motion, sharp in raw]
    ranked = [t for t, _ in sorted(scored, key=lambda x: -x[1])]

    if seed is not None:
        import random
        rnd = random.Random(seed)
        pool = ranked[:max(budget * 2, budget)]
        rnd.shuffle(pool)
        chosen = []
        for t in pool:
            if all(abs(t - c) >= min_gap_s for c in chosen):
                chosen.append(t)
            if len(chosen) >= budget:
                break
    else:
        chosen = []
        limit = max(0, budget - int(coverage_slots or 0))
        for t in ranked:
            if all(abs(t - c) >= min_gap_s for c in chosen):
                chosen.append(t)
            if len(chosen) >= limit:
                break

    total = len(coarse)
    for i in range(budget):
        t = int(round(i * (total - 1) / max(1, budget - 1))) if budget > 1 else 0
        if t not in chosen:
            chosen.append(t)
        if len(chosen) >= budget:
            break
    for t in ranked:
        if len(chosen) >= budget:
            break
        if t not in chosen:
            chosen.append(t)

    return sorted(chosen[:budget])


def extract_hires(path: str, times: list, workdir: str, width: int = 768) -> list:
    """按时间点抽高清帧，返回 [(time_s, path)]。"""
    os.makedirs(workdir, exist_ok=True)
    out = []
    for i, t in enumerate(times):
        dst = os.path.join(workdir, "h_%03d.jpg" % i)
        subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", "%.2f" % t, "-i", path, "-frames:v", "1",
                        "-vf", "scale=%d:-2" % width, "-q:v", "3", dst],
                       check=True, capture_output=True)
        if os.path.exists(dst):
            out.append((float(t), dst))
    return out


def dedupe(frames: list, min_gap_s: float = 0.8) -> list:
    out = []
    for t, p in frames:
        if not out or t - out[-1][0] >= min_gap_s:
            out.append((t, p))
    return out

def extract_even(path: str, duration_s: float, n: int, workdir: str, width: int = 0) -> list:
    """全片均匀抽 n 张帧，返回 [(t, path)]。width=0 保留原生分辨率。

    为什么要有：两遍式按运动峰值切窗，静态违规（停车/压线）在峰值以外的时刻，
    整段可能抽不到证据；均匀帧覆盖全片，28 条真实内容实测沉默率 12/34 → 7/34。
    """
    os.makedirs(workdir, exist_ok=True)
    n = max(1, int(n))
    times = [round(duration_s * (i + 1) / (n + 1.0), 2) for i in range(n)]
    out = []
    for i, t in enumerate(times):
        dst = os.path.join(workdir, "e_%03d.jpg" % i)
        try:
            extract_native(path, t, dst)
        except Exception:
            continue
        if not os.path.exists(dst):
            continue
        if width and width > 0:
            try:
                from PIL import Image
                im = Image.open(dst)
                if im.width > width:
                    im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
                    im.save(dst, quality=90)
            except Exception:
                pass
        out.append((t, dst))
    return out


def extract_native(path: str, t: float, dst: str) -> str:
    """按时间点抽一张原始分辨率帧，给 ROI 裁剪用（不缩放，保住车标像素）。"""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", "%.2f" % t, "-i", path, "-frames:v", "1", "-q:v", "2", dst],
                   check=True, capture_output=True)
    return dst