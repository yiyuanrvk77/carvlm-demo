# -*- coding: utf-8 -*-
import io
p = "eval/detector.py"
s = io.open(p, encoding="utf-8").read()
old = "                    ox = int(gx * W / tiles * 0.2)"
if old in s:
    start = s.index(old)
    end = s.index("                    if x1 - x0 < 8", start)
    new = ("                    pad_x = int(W / tiles * 0.2)\n"
           "                    pad_y = int(H / tiles * 0.2)\n"
           "                    x0 = max(0, int(gx * W / tiles) - pad_x)\n"
           "                    y0 = max(0, int(gy * H / tiles) - pad_y)\n"
           "                    x1 = min(W, int((gx + 1) * W / tiles) + pad_x)\n"
           "                    y1 = min(H, int((gy + 1) * H / tiles) + pad_y)\n")
    s = s[:start] + new + s[end:]
    io.open(p, "w", encoding="utf-8").write(s)
    print("detector patched")
else:
    print("detector already")

g = "eval/gate.py"
t = io.open(g, encoding="utf-8").read()
if "BIG_CAR_PX" not in t:
    anchor = 'SAMPLE_N = int(os.environ.get("CARVLM_GATE_SAMPLE_N", "8") or 8)'
    add = (anchor + "\n"
           "# 车够大时可以放宽清晰度：387px 的车即使模糊到 31.6，也比 120px 的清晰车更好判\n"
           'BIG_CAR_PX = int(os.environ.get("CARVLM_GATE_BIG_CAR_PX", "300") or 300)\n'
           'BIG_CAR_SHARP_RATIO = float(os.environ.get("CARVLM_GATE_BIG_CAR_SHARP_RATIO", "0.6") or 0.6)')
    t = t.replace(anchor, add, 1)
    old2 = ("            if w >= car_px and sharp >= sharp_min:\n"
            "                any_ok = True")
    new2 = ("            eff_sharp = sharp if w < BIG_CAR_PX else sharp_min * BIG_CAR_SHARP_RATIO\n"
            "            if w >= car_px and sharp >= eff_sharp:\n"
            "                any_ok = True")
    assert old2 in t, "gate anchor missing"
    t = t.replace(old2, new2, 1)
    io.open(g, "w", encoding="utf-8").write(t)
    print("gate patched")
else:
    print("gate already")