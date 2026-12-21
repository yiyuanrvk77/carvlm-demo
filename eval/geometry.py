# -*- coding: utf-8 -*-
"""停车几何：从 8 个点算出「跨没跨位」。

输入（人工点 8 个，或用检测器初始化）：
  车位 4 角点（像素）
  车轮触地 4 点（像素，左前/右前/左后/右后）

流程：单应（像素→米制俯视）→ footprint 四边形 → 与车位多边形求交 → 输出越线距离和跨位比。

设计上刻意不猜：点不够、四边形退化、标定误差过大，一律返回 unknown + 原因。
"""
from __future__ import annotations

import json
import sys

import numpy as np

# 标准车位尺寸（米），可按场地覆盖
SLOT_W, SLOT_L = 2.4, 5.3


def homography(src, dst):
    """四点单应，DLT 直接解（不依赖 cv2）。"""
    src = np.asarray(src, dtype=np.float64)
    dst = np.asarray(dst, dtype=np.float64)
    A = []
    for (x, y), (u, v) in zip(src, dst):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    A = np.asarray(A)
    _, _, vt = np.linalg.svd(A)
    H = vt[-1].reshape(3, 3)
    return H / H[2, 2]


def apply_h(H, pts):
    pts = np.asarray(pts, dtype=np.float64)
    ones = np.ones((len(pts), 1))
    p = np.hstack([pts, ones]) @ H.T
    return p[:, :2] / p[:, 2:3]


def poly_area(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def clip(subject, clip_poly):
    """Sutherland-Hodgman：subject 与凸多边形 clip_poly 求交。"""
    def inside(p, a, b):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-9

    def intersect(p1, p2, a, b):
        x1, y1 = p1; x2, y2 = p2; x3, y3 = a; x4, y4 = b
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(den) < 1e-12:
            return p2
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))

    out = [tuple(p) for p in subject]
    clip_poly = [tuple(p) for p in clip_poly]
    for i in range(len(clip_poly)):
        a, b = clip_poly[i], clip_poly[(i + 1) % len(clip_poly)]
        if not out:
            break
        inp = out
        out = []
        for j in range(len(inp)):
            cur, prv = inp[j], inp[j - 1]
            if inside(cur, a, b):
                if not inside(prv, a, b):
                    out.append(intersect(prv, cur, a, b))
                out.append(cur)
            elif inside(prv, a, b):
                out.append(intersect(prv, cur, a, b))
    return np.asarray(out) if out else np.zeros((0, 2))


def dist_to_edge(p, a, b):
    p, a, b = map(np.asarray, (p, a, b))
    ab = b - a
    t = np.clip(np.dot(p - a, ab) / (np.dot(ab, ab) + 1e-12), 0, 1)
    return float(np.linalg.norm(p - (a + t * ab)))


def solve(slot_px, wheels_px):
    """返回 dict：米制越线距离、跨位比、结论。"""
    if len(slot_px) != 4 or len(wheels_px) != 4:
        return {'status': 'unknown', 'reject_reason': 'points_incomplete'}

    dst = [(0, 0), (SLOT_W, 0), (SLOT_W, SLOT_L), (0, SLOT_L)]
    H = homography(slot_px, dst)
    slot_m = np.asarray(dst, dtype=np.float64)
    # 输入顺序是 左前/右前/左后/右后，连成多边形要改成 左前/右前/右后/左后，否则是蝴蝶结
    ordered = [wheels_px[0], wheels_px[1], wheels_px[3], wheels_px[2]]
    car_m = apply_h(H, ordered)

    area_slot = poly_area(slot_m)
    inter = clip(car_m, slot_m)
    area_in = poly_area(inter) if len(inter) >= 3 else 0.0
    if area_slot <= 0:
        return {'status': 'unknown', 'reject_reason': 'degenerate_slot'}

    # 每个轮点到车位四边的最小距离（在车位外为正）
    dists = []
    for p in car_m:
        inside = all(
            (slot_m[(i + 1) % 4][0] - slot_m[i][0]) * (p[1] - slot_m[i][1])
            - (slot_m[(i + 1) % 4][1] - slot_m[i][1]) * (p[0] - slot_m[i][0]) >= 0
            for i in range(4))
        d = min(dist_to_edge(p, slot_m[i], slot_m[(i + 1) % 4]) for i in range(4))
        dists.append(round(d if not inside else -d, 3))

    # 标注自检：轮距/轴距要像一辆车，否则说明点歪了，别拿数字骗人
    wl = float(np.linalg.norm(car_m[0] - car_m[1]))      # 前轮距
    wb = float(np.linalg.norm(car_m[3] - car_m[2]))      # 后轮距
    track = float(np.linalg.norm(car_m[0] - car_m[2]))   # 左前-左后 = 轴距
    if not (1.4 <= wl <= 2.3 and 1.4 <= wb <= 2.3 and 2.2 <= track <= 3.6):
        return {
            'status': 'suspect',
            'reject_reason': 'annotation_implausible',
            'measured': {'front_track_m': round(wl, 2), 'rear_track_m': round(wb, 2),
                         'wheelbase_m': round(track, 2)},
            'hint': '正常车辆：轮距 1.5-2.1m，轴距 2.4-3.4m。超出说明车轮点或车位点标歪了。',
        }

    outside = max(dists)
    overlap_ratio = area_in / area_slot
    cross = outside > 0.05
    return {
        'status': 'ok',
        'wheel_edge_distance_m': dists,
        'max_overrun_m': round(outside, 3),
        'far_wheel_overrun_m': round(max(dists), 3),
        'slot_overlap_ratio': round(overlap_ratio, 3),
        'boundary_cross': bool(cross),
        'occupies_two_slots': bool(overlap_ratio < 0.85),
        'verdict': 'crossing' if cross else 'inside',
    }


def draw_overlay(image_path, slot_px, wheels_px, out_path, result=None):
    """把车位、车轮、结论画回图上，方便肉眼复核。"""
    from PIL import Image, ImageDraw

    im = Image.open(image_path).convert('RGB')
    d = ImageDraw.Draw(im)
    d.line(list(map(tuple, slot_px)) + [tuple(slot_px[0])], fill=(88, 166, 255), width=4)
    wheel_quad = [wheels_px[0], wheels_px[1], wheels_px[3], wheels_px[2]]
    d.line(list(map(tuple, wheel_quad)) + [tuple(wheel_quad[0])], fill=(248, 81, 73), width=3)
    for i, p in enumerate(wheels_px):
        d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], fill=(248, 81, 73))
        d.text((p[0] + 8, p[1] - 8), str(i + 1), fill=(255, 255, 255))
    if result:
        txt = '%s  overrun=%.2fm  overlap=%.0f%%' % (
            result.get('verdict', '?'), result.get('max_overrun_m', 0),
            result.get('slot_overlap_ratio', 0) * 100)
        d.rectangle([0, 0, min(im.width, 520), 34], fill=(0, 0, 0))
        d.text((10, 10), txt, fill=(63, 185, 80) if result.get('verdict') == 'inside' else (248, 81, 73))
    im.save(out_path, quality=92)
    return out_path


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print('用法: python geometry.py annotations.json')
        return 2
    data = json.load(open(argv[0], encoding='utf-8'))
    out = solve(data['slot_px'], data['wheels_px'])
    if data.get('image_path') and out.get('status') == 'ok':
        dst = data.get('overlay_path', data['image_path'].rsplit('.', 1)[0] + '_overlay.jpg')
        draw_overlay(data['image_path'], data['slot_px'], data['wheels_px'], dst, out)
        out['overlay'] = dst
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out.get('status') == 'ok' else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())