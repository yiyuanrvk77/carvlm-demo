# -*- coding: utf-8 -*-
import io
p = "eval/gate.py"
s = io.open(p, encoding="utf-8").read()
if "FULL_SCAN" not in s:
    anchor = '    if any_ok:\n        return {"ok": True, "reason": "", "max_car_px": best_ok_px,'
    new = ('    # 抽样帧里没车时，再全量扫一遍：车可能只出现在没被抽到的几帧里\n'
           '    # （b5-40：16 帧里只有 m_12 有车，8 帧均匀抽样正好跳过它）\n'
           '    if not any_ok and len(paths) > len(sample):\n'
           '        for p in paths:\n'
           '            if p in sample:\n'
           '                continue\n'
           '            try:\n'
           '                im = Image.open(p).convert("L")\n'
           '            except Exception:\n'
           '                continue\n'
           '            W, H = im.size\n'
           '            for x1, y1, x2, y2, score, cls in DET.detect_robust(p):\n'
           '                if cls not in ("car", "bus", "truck"):\n'
           '                    continue\n'
           '                w = int(x2 - x1)\n'
           '                box = (max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2)))\n'
           '                if box[2] - box[0] < 2 or box[3] - box[1] < 2:\n'
           '                    continue\n'
           '                sharp = sharp_of(im.crop(box))\n'
           '                if w > best_px:\n'
           '                    best_px = w\n'
           '                if sharp > best_sharp:\n'
           '                    best_sharp = sharp\n'
           '                eff_sharp = sharp if w < BIG_CAR_PX else sharp_min * BIG_CAR_SHARP_RATIO\n'
           '                if w >= car_px and sharp >= eff_sharp:\n'
           '                    any_ok = True\n'
           '                    if w > best_ok_px:\n'
           '                        best_ok_px, best_ok_sharp = w, sharp\n'
           '        best_sharp = round(best_sharp, 1)\n'
           '\n' + anchor)
    assert anchor in s, "gate anchor missing"
    s = s.replace(anchor, new, 1)
    s = s.replace("# 抽样帧里没车时，再全量扫一遍", "# FULL_SCAN: 抽样帧里没车时，再全量扫一遍", 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("gate full-scan patched")
else:
    print("already")