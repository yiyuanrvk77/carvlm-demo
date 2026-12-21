# -*- coding: utf-8 -*-
"""两遍式抽帧的覆盖率对照：1fps 均匀采样 vs 切窗+3fps。

构造一段 30s 视频，在指定时刻插入 1.2s 的红色事件块（模拟闯红灯/加塞这种
2 秒级瞬态）。比较两种抽帧能否采到事件窗内的帧。

用法：python eval/bench_twopass.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frames as F  # noqa: E402
import twopass as T  # noqa: E402

EVENTS = [6.4, 11.8, 17.3, 22.9, 27.1]
DUR, EV_LEN = 30.0, 1.2


def make(path, start):
    vf = ("drawbox=x=100:y=70:w=140:h=90:color=red@1:t=fill:"
          "enable='between(t,%.2f,%.2f)'" % (start, start + EV_LEN))
    subprocess.run([F.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=%d" % int(DUR),
                    "-vf", vf, "-pix_fmt", "yuv420p", path], check=True, capture_output=True)
    return path


def in_event(t, start):
    return start - 0.15 <= t <= start + EV_LEN + 0.15


def run():
    rows = []
    with tempfile.TemporaryDirectory(prefix="bench-") as tmp:
        for ev in EVENTS:
            vid = make(os.path.join(tmp, "v%.1f.mp4" % ev), ev)
            info = F.probe(vid)

            # A: 1fps 均匀 + 峰值预算 8（现状）
            coarse = F.extract_coarse(vid, os.path.join(tmp, "c%.1f" % ev), fps=1.0)
            picks = F.pick_peaks(coarse, 8)
            base_hits = sum(1 for t in picks if in_event(t, ev))

            # B: 两遍式
            tw = T.build(vid, info["duration_s"], os.path.join(tmp, "t%.1f" % ev))
            tp_hits = sum(1 for t, _ in tw["frames"] if in_event(t, ev))
            rows.append({"event_at": ev, "baseline_frames": len(picks),
                         "baseline_hits": base_hits, "two_pass_frames": len(tw["frames"]),
                         "two_pass_hits": tp_hits, "plan_s": tw["plan_s"],
                         "extract_s": tw["extract_s"]})
    return rows


if __name__ == "__main__":
    rows = run()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "twopass-bench.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok_a = sum(1 for r in rows if r["baseline_hits"] > 0)
    ok_b = sum(1 for r in rows if r["two_pass_hits"] > 0)
    print(json.dumps({"events": len(rows), "baseline_hit": ok_a, "two_pass_hit": ok_b,
                      "avg_frames_b": round(sum(r["two_pass_frames"] for r in rows) / len(rows), 1),
                      "avg_plan_s": round(sum(r["plan_s"] for r in rows) / len(rows), 2)},
                     ensure_ascii=False))