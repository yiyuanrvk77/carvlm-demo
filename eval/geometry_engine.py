# -*- coding: utf-8 -*-
"""可计算的停车几何证据层（纯 Python，无模型依赖）。

输入来自后续 GroundingDINO/SAM2/线检测 adapter 的 mask/polygon；
输出是带 frame/wheel/line/side 的事实，供 evidence_contract 和判定层使用。

坐标系约定：像素坐标，x 向右，y 向下；polygon 为 [(x,y), ...]。
"""
from __future__ import annotations

import math


def _pt(p):
    if isinstance(p, dict):
        return float(p.get("x")), float(p.get("y"))
    return float(p[0]), float(p[1])


def point_in_polygon(point, polygon, include_boundary=True):
    """射线法。boundary 用距离近似处理。"""
    x, y = _pt(point)
    poly = [_pt(p) for p in polygon or []]
    if len(poly) < 3:
        return False
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        intersects = ((yi > y) != (yj > y)) and \
            (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi)
        if intersects:
            inside = not inside
        j = i
    if include_boundary and point_segment_distance(point, poly[-1], poly[0]) <= 1e-6:
        return True
    if include_boundary:
        for i in range(1, len(poly)):
            if point_segment_distance(point, poly[i - 1], poly[i]) <= 1e-6:
                return True
    return inside


def point_segment_distance(point, a, b):
    px, py = _pt(point)
    ax, ay = _pt(a)
    bx, by = _pt(b)
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy)


def polygon_bbox(polygon):
    pts = [_pt(p) for p in polygon or []]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _bbox_intersects(a, b):
    if not a or not b:
        return False
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def polygon_overlap_ratio(poly_a, poly_b, grid=32):
    """用网格采样估计 A 被 B 覆盖的面积比例（0..1）。"""
    if not poly_a or not poly_b:
        return 0.0
    ba, bb = polygon_bbox(poly_a), polygon_bbox(poly_b)
    if not _bbox_intersects(ba, bb):
        return 0.0
    x0, y0 = max(ba[0], bb[0]), max(ba[1], bb[1])
    x1, y1 = min(ba[2], bb[2]), min(ba[3], bb[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    hit = total = 0
    for iy in range(grid):
        y = y0 + (iy + 0.5) * (y1 - y0) / grid
        for ix in range(grid):
            x = x0 + (ix + 0.5) * (x1 - x0) / grid
            if point_in_polygon((x, y), poly_a):
                total += 1
                if point_in_polygon((x, y), poly_b):
                    hit += 1
    return hit / float(total) if total else 0.0


def wheel_line_relation(wheel_point, line_polygon, slot_polygon=None, tolerance_px=6.0):
    """返回 wheel 与 line 的关系：线内 / 线上 / 线外。

    slot_polygon 给出时，用 slot 内部定义“线内”；否则用 line polygon 内部。
    """
    poly = [_pt(p) for p in (line_polygon or [])]
    if len(poly) < 2:
        return "unknown"
    inside_poly = slot_polygon or (poly if len(poly) >= 3 else None)
    if inside_poly and point_in_polygon(wheel_point, inside_poly):
        return "线内"
    dist = min(point_segment_distance(wheel_point, poly[i - 1], poly[i])
               for i in range(1, len(poly)))
    if dist <= float(tolerance_px):
        return "线上"
    return "线外"


def wheel_line_facts(frame, wheels, zones, tolerance_px=6.0):
    """wheels: [{wheel, point}]；zones: [{line, polygon, slot_polygon?}]。"""
    out = []
    for w in wheels or []:
        wheel = str(w.get("wheel") or "").strip()
        point = w.get("point")
        if not wheel or point is None:
            continue
        for z in zones or []:
            line = str(z.get("line") or "").strip()
            poly = z.get("polygon") or []
            if not line or len(poly) < 2:
                continue
            side = wheel_line_relation(point, poly, z.get("slot_polygon"), tolerance_px)
            if side == "unknown":
                continue
            out.append({"wheel": wheel, "line": line, "side": side, "frame": int(frame),
                        "distance_px": round(min(point_segment_distance(point, poly[i - 1], poly[i])
                                                   for i in range(1, len(poly))), 2)})
    return out


def two_slot_occupancy(vehicle_mask, slots, min_ratio=0.15):
    """返回被车身 mask 覆盖超过阈值的车位编号。"""
    out = []
    for slot in slots or []:
        sid = str(slot.get("id") or slot.get("slot") or "").strip()
        poly = slot.get("polygon") or []
        ratio = polygon_overlap_ratio(vehicle_mask, poly)
        if sid and ratio >= float(min_ratio):
            out.append({"slot": sid, "overlap": round(ratio, 3)})
    return out


def passage_blocked(vehicle_mask, passage_polygon, min_ratio=0.25):
    ratio = polygon_overlap_ratio(vehicle_mask, passage_polygon)
    return {"blocked": ratio >= float(min_ratio), "overlap": round(ratio, 3)}


def summarize_geometry(wheel_lines, slot_hits=None, passage=None):
    sides = {}
    for w in wheel_lines or []:
        sides.setdefault(w.get("wheel"), []).append(w.get("side"))
    facts = []
    for wheel, vals in sides.items():
        if "线上" in vals or "线外" in vals:
            facts.append({"kind": "wheel_line", "wheel": wheel, "sides": vals})
    if slot_hits and len({x.get("slot") for x in slot_hits}) >= 2:
        facts.append({"kind": "two_slot_occupancy", "slots": slot_hits})
    if passage and passage.get("blocked"):
        facts.append({"kind": "passage_blocked", "overlap": passage.get("overlap")})
    return facts
