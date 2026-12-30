# -*- coding: utf-8 -*-
"""v11 视频事实包：多模态底座 + 工程调优证据 + 摘要质检。"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import detector as DET  # noqa: E402
import claim_gate as CG
import eval_policy as EP
import summary_postprocess as SP  # noqa: E402
import frame_policy as FP  # noqa: E402
import subjectcrop as SUBJCROP  # noqa: E402
import video_integrity as VINT  # noqa: E402
from modelname_map import brands_of  # noqa: E402


OBJECT_TERMS = [
    "深色大型SUV", "大型SUV", "SUV", "白色面包车", "面包车", "白色车辆", "轿车",
    "乘用车", "新能源轿车", "方向盘", "中控屏", "仪表盘", "转向灯", "刹车灯",
    "尾灯", "车牌", "车标", "尾标", "花坛", "绿化带", "路肩", "积雪", "雪天",
    "夜间", "路灯", "道路", "城市道路", "机动车道", "对向车道", "相邻车道",
    "停车位", "车位线", "停车泊位线", "禁停标识", "人行道", "盲道", "黄色网格线",
    "通道", "出入口", "消防通道", "地下车库", "地库", "停车场", "充电桩",
    "斑马线", "停止线", "车道线", "黄色实线", "路口", "行人", "电动车", "自行车",
]

TERM_ALIASES = {
    "停车位": ["停车位", "车位", "泊位"],
    "车位线": ["车位线", "停车线", "泊位线"],
    "车道线": ["车道线", "车道分隔线", "车道标线", "白色虚线", "白色实线", "导向标线", "导向线"],
    "白色车辆": ["白色车辆", "白色车", "白色SUV", "白色轿车", "白色理想"],
    "深色大型SUV": ["深色大型SUV", "黑色大型SUV", "深色SUV", "黑色SUV"],
    "大型SUV": ["大型SUV", "SUV"],
    "花坛": ["花坛", "花池", "绿化带"],
    "绿化带": ["绿化带", "花坛", "花池"],
    "路肩": ["路肩", "路边", "道路边缘"],
    "车牌": ["车牌", "号牌", "牌照"],
    "转向灯": ["转向灯", "尾灯", "灯光"],
    "白色面包车": ["白色面包车", "面包车"],
    "停车场": ["停车场", "停车区", "停车场地", "充电站", "车库", "车位区"],
    "中控屏": ["中控屏", "中控大屏", "中控屏幕", "悬浮大屏", "屏幕"],
    "道路": ["道路", "路面", "公路", "街道", "车道"],
    "城市道路": ["城市道路", "道路", "路面", "车道", "公路", "街道"],
    "车标": ["车标", "尾标", "字标", "品牌标识", "LOGO", "logo", "车徽"],
    "刹车灯": ["刹车灯", "制动灯", "刹车", "制动"],
    "斑马线": ["斑马线", "人行横道"],
    "宝马": ["宝马", "BMW"],
    "陕西省": ["陕西省", "陕西"],
    "西安": ["西安", "西安市"],
}

BANNED_CONCLUSIONS = [
    "无违规", "未发现违规", "没有违规", "未见违规", "不构成违规",
    "不构成可直接提交交管部门的违停举报材料", "不构成可直接核验的违停证据",
    "暂无需", "无需处置", "无需投诉", "未发现压线", "无可见压线",
    "未占用机动车道通行空间", "未占用", "停放规范", "不存在违规",
    "未呈现任何可指认的道路交通违规行为", "未呈现违规行为", "未出现违规行为",
    "不存在违规行为", "未发现违规行为", "没有违规行为",
    "现有画面不足以确认是否违规", "现有画面不足以确认是否存在违规", "需结合现场禁停标识",
    "需结合禁停标识", "需人工复核", "需结合现场道路通行规则", "不构成最终结论",
]

BANNED_PATTERNS = [
    r"未呈现[^。；;\n]{0,40}(?:违规|违停|违法行为)[^。；;\n]{0,20}",
    r"未出现[^。；;\n]{0,40}(?:违规|违停|违法行为)[^。；;\n]{0,20}",
    r"(?:未发现|未见|没有发现)[^。；;\n]{0,40}(?:违规|违停)[^。；;\n]{0,20}",
    r"不构成[^。；;\n]{0,40}(?:违规|违停)[^。；;\n]{0,20}",
    r"(?:暂|目前)?无需(?:向交管部门)?(?:投诉|处置|举报|处理)",
]


def _num(v):
    try:
        return float(v)
    except Exception:
        return None


def _sec(v):
    n = _num(v)
    return None if n is None else round(n / 1000.0, 2)


def _compact(text, n=500):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:n]


def normalize_conclusion_text(text):
    s = str(text or "").strip()
    gaps = []
    replacements = [
        (r"[，,；;]?\s*(?:画面|视频|摘要)?(?:中)?(?:未发现|没有发现|未见|无可见)[^。；;，,]{0,60}?(?:违规|压线|占道|违停|异常)(?:形态|行为|特征)?", ""),
        (r"[，,；;]?\s*(?:未发现|没有发现|未见|无可见)[^。；;，,]{0,50}?(?:压线|占道|违停|违规)[^。；;，,]{0,40}", ""),
        (r"(?:画面|视频|现有证据)?[^。；;，,]{0,30}不构成(?:可[^。；;，,]{0,50})?(?:违停|违规)(?:证据|举报材料)?", ""),
        (r"(?:暂|目前)?无需(?:向交管部门)?(?:投诉|处置|举报|处理)", ""),
        (r"无可见压线、占道违规特征", "暂未看到完整车位线和禁停标识，是否违规需复核"),
        (r"未占用机动车道通行空间", "位于道路旁积雪路肩附近，是否属于允许停车区域需复核"),
        (r"未占用[^。；;，,]{0,35}", "是否占用相关区域需复核"),
        (r"无违规", ""),
        (r"未发现违规", ""),
        (r"未见违规", ""),
        (r"不存在违规", ""),
    ]
    for pat, repl in replacements:
        if re.search(pat, s):
            gaps.append("画面未提供足以确认违规的完整证据，需结合禁停标识、车位线和完整车牌复核")
            s = re.sub(pat, repl, s)
    s = re.sub(r"\s*[，,；;]\s*([。！？])", r"\1", s)
    s = re.sub(r"([，,；;]\s*){2,}", "，", s)
    s = re.sub(r"\s+", " ", s).strip(" ，,；;")
    return s, sorted(set(gaps))


def _frames_from_records(frame_records):
    out = []
    for rec in frame_records or []:
        if isinstance(rec, dict):
            fi, t, path = rec.get("frame_index"), rec.get("time_s"), rec.get("path")
        else:
            try:
                idx, t, path = rec
                fi = int(idx)
            except Exception:
                fi, t, path = None, None, ""
        out.append({"frame_index": fi, "time_s": None if t is None else round(float(t), 2), "path": path})
    return out


def _iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    w, h = max(0.0, x2 - x1), max(0.0, y2 - y1)
    inter = w * h
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _position(cx, cy):
    x = "左侧" if cx < 0.38 else ("右侧" if cx > 0.62 else "中部")
    y = "上部" if cy < 0.38 else ("下部" if cy > 0.65 else "中部")
    if x == "中部" and y == "中部": return "画面中部"
    if x == "中部": return "画面" + y
    if y == "中部": return "画面" + x
    return "画面" + x + y

def _sharpness(arr):
    import numpy as np
    a = np.asarray(arr, dtype=np.float32)
    if a.ndim != 2 or a.shape[0] < 3 or a.shape[1] < 3: return 0.0
    lap = (-4*a[1:-1,1:-1] + a[:-2,1:-1] + a[2:,1:-1] + a[1:-1,:-2] + a[1:-1,2:])
    return float(lap.var())


def frame_detection_audit(frame_records):
    from PIL import Image
    import numpy as np
    out = []
    for rec in _frames_from_records(frame_records):
        item = {"frame_index": rec["frame_index"], "time_s": rec["time_s"], "mode": "error",
                "count": 0, "detections": [], "best_box": None, "best_conf": 0.0,
                "car_width_px": 0, "car_area_ratio": 0.0, "sharp_full": 0.0, "sharp_car": 0.0,
                "image_size": None}
        try:
            with Image.open(rec["path"]) as im:
                W,H = im.size; gray = np.asarray(im.convert("L"), dtype=np.float32)
            item["image_size"] = [W,H]; item["sharp_full"] = round(_sharpness(gray),1)
            boxes, meta = DET.detect_robust_meta(rec["path"])
            boxes = [b for b in boxes if b[5] in ("car","bus","truck")]
            item.update({"mode": meta.get("mode"), "count": len(boxes), "detector_meta": meta})
            dets = []
            for b in boxes:
                x1,y1,x2,y2,score,cls = b
                bx = (max(0,int(x1)), max(0,int(y1)), min(W,int(x2)), min(H,int(y2)))
                if bx[2]-bx[0] < 2 or bx[3]-bx[1] < 2: continue
                crop = gray[bx[1]:bx[3], bx[0]:bx[2]]
                dets.append({"bbox":[round(float(v),1) for v in bx], "score":round(float(score),3), "cls":cls,
                             "width_px":int(bx[2]-bx[0]), "area_ratio":round(float((bx[2]-bx[0])*(bx[3]-bx[1]))/max(1.0,W*H),4),
                             "sharp":round(_sharpness(crop),1)})
            dets.sort(key=lambda d:(d["width_px"], d["score"]), reverse=True)
            item["detections"] = dets
            if dets:
                best = dets[0]
                item.update({"best_box":best["bbox"], "best_conf":best["score"], "car_width_px":best["width_px"],
                             "car_area_ratio":best["area_ratio"], "sharp_car":best["sharp"]})
        except Exception as e:
            item["error"] = str(e)[:200]
        out.append(item)
    return out


def yolo_tracks(frame_records, min_len=2, detections=None):
    recs = _frames_from_records(frame_records)
    audit = {int(x.get("frame_index")): x for x in (detections or []) if x.get("frame_index") is not None}
    tracks = []
    for ordinal, rec in enumerate(recs, 1):
        try:
            from PIL import Image
            with Image.open(rec["path"]) as im: W,H = im.size
        except Exception:
            W,H = 1.0,1.0
        if detections is not None:
            row = audit.get(int(rec["frame_index"])) or {}
            dets = [{"bbox":d["bbox"],"score":d["score"],"cls":d["cls"]} for d in (row.get("detections") or [])]
        else:
            try:
                boxes,_ = DET.detect_robust_meta(rec["path"])
                dets = [{"bbox":[float(v) for v in d[:4]],"score":float(d[4]),"cls":d[5]} for d in boxes if d[5] in ("car","bus","truck")]
            except Exception:
                dets = []
        used = set()
        for tr in tracks:
            if ordinal - tr["_last_ord"] > 2: continue
            best,bi = 0.0,-1
            for j,d in enumerate(dets):
                if j in used: continue
                v = _iou(tr["_last_box"], d["bbox"])
                if v > best: best,bi = v,j
            if best >= 0.20:
                d = dets[bi]; tr["_boxes"].append(tuple(float(v) for v in d["bbox"])); tr["_frames"].append(rec["frame_index"])
                tr["_times"].append(rec["time_s"]); tr["_scores"].append(float(d["score"])); tr["_last_box"] = tuple(float(v) for v in d["bbox"])
                tr["_last_ord"] = ordinal; used.add(bi)
        for j,d in enumerate(dets):
            if j in used: continue
            box = tuple(float(v) for v in d["bbox"])
            tracks.append({"_boxes":[box], "_frames":[rec["frame_index"]], "_times":[rec["time_s"]], "_scores":[float(d["score"])],
                           "_last_box":box, "_last_ord":ordinal, "_W":W, "_H":H})
    out = []
    for k,tr in enumerate(tracks,1):
        if len(tr["_frames"]) < min_len: continue
        W = float(tr.get("_W") or 1.0); H = float(tr.get("_H") or 1.0); boxes = tr["_boxes"]
        cxs = [((b[0]+b[2])/2.0)/W for b in boxes]; cys = [((b[1]+b[3])/2.0)/H for b in boxes]
        areas = [((b[2]-b[0])*(b[3]-b[1]))/max(1.0,W*H) for b in boxes]
        ious = [_iou(boxes[i],boxes[i+1]) for i in range(len(boxes)-1)]
        dx = cxs[-1]-cxs[0]; dy = cys[-1]-cys[0]
        if abs(dx) <= 0.07 and abs(dy) <= 0.07: motion = "画面内框位基本稳定"
        elif abs(dx) >= abs(dy): motion = "框位向画面%s移动" % ("右" if dx>0 else "左")
        else: motion = "框位向画面%s移动" % ("下" if dy>0 else "上")
        area_trend = "面积增大" if areas[-1] > areas[0]*1.25 else ("面积减小" if areas[-1] < areas[0]*0.8 else "面积大致稳定")
        bi = max(range(len(areas)), key=lambda i:areas[i])
        out.append({"track_id":"Y%d"%k, "first_frame":tr["_frames"][0], "last_frame":tr["_frames"][-1],
                    "frames":tr["_frames"], "start_s":tr["_times"][0], "end_s":tr["_times"][-1],
                    "n_frames":len(tr["_frames"]), "mean_confidence":round(sum(tr["_scores"])/len(tr["_scores"]),3),
                    "mean_area_ratio":round(sum(areas)/len(areas),4), "mean_iou":round(sum(ious)/len(ious),3) if ious else 1.0,
                    "frame_motion":motion, "area_trend":area_trend, "mean_position":_position(sum(cxs)/len(cxs),sum(cys)/len(cys)),
                    "center_dx":round(dx,3), "center_dy":round(dy,3), "best_frame":tr["_frames"][bi],
                    "best_box":[round(float(v),1) for v in boxes[bi]], "best_area_ratio":round(areas[bi],4),
                    "camera_motion_confounded":True,
                    "fact":"同一车辆轨迹出现在%s，%s，%s；镜头自身在移动，不能仅凭框位判断车辆物理运动" % ("、".join("帧%s"%x for x in tr["_frames"]),motion,area_trend),
                    "source":"yolo_track"})
    out.sort(key=lambda x:(-x["n_frames"], -x["mean_area_ratio"]))
    for i,tr in enumerate(out,1): tr["track_id"] = "Y%d"%i
    return out


def pick_shot_aware_frames(frame_records, budget, scenes):
    recs = sorted(_frames_from_records(frame_records), key=lambda x:(x.get("frame_index") is None, x.get("frame_index") or 0))
    budget = max(1,min(int(budget or 12),len(recs)))
    if not recs: return [], {"strategy":"none","reason":"no_frames"}
    ranges = []
    for sc in scenes or []:
        fr = sc.get("frame_range") if isinstance(sc,dict) else None
        if not isinstance(fr,list) or not fr: continue
        try: lo,hi = int(fr[0]),int(fr[-1])
        except Exception: continue
        if hi < lo: lo,hi = hi,lo
        ranges.append((lo,hi))
    if not ranges:
        idx = [0] if budget == 1 else sorted({round(j*(len(recs)-1)/(budget-1)) for j in range(budget)})
        return [recs[i] for i in idx], {"strategy":"uniform","reason":"no_scene_ranges","budget":budget}
    picked = []
    for lo,hi in ranges:
        if len(picked) >= budget: break
        picked.append(lo + (hi-lo)//2)
    for k,(lo,hi) in enumerate(ranges):
        if len(picked) >= budget: break
        edge = lo if k%2==0 else hi
        if edge not in picked: picked.append(edge)
    if len(picked) < budget:
        need = budget-len(picked)
        extra = [round(j*(len(recs)-1)/(need-1)) for j in range(need)] if need > 1 else [len(recs)//2]
        for i in extra:
            if i not in picked: picked.append(i)
    picked = sorted(set(max(0,min(len(recs)-1,i)) for i in picked))[:budget]
    if len(picked) < budget:
        for i in range(len(recs)):
            if i not in picked: picked.append(i)
            if len(picked) >= budget: break
    return [recs[i] for i in picked], {"strategy":"shot_aware_plus_uniform","reason":"每场景至少一帧，再用均匀帧补足同预算","budget":budget,"scene_n":len(ranges),"picked_indices":picked}

def _scene_coverage(selected_frames, scenes):
    ranges = []
    for sc in scenes or []:
        fr = sc.get("frame_range") if isinstance(sc,dict) else None
        if not isinstance(fr,list) or not fr: continue
        try: lo,hi = int(fr[0]),int(fr[-1])
        except Exception: continue
        if hi < lo: lo,hi = hi,lo
        ranges.append({"title":sc.get("title") or "","start":lo,"end":hi})
    cov = []
    for r in ranges:
        r["picked"] = sorted({int(f) for f in selected_frames if r["start"] <= int(f) <= r["end"]})
        cov.append(bool(r["picked"]))
    return {"scene_n":len(ranges),"covered_n":sum(cov),"coverage_pct":round(100.0*sum(cov)/len(ranges),1) if ranges else None,"scenes":ranges}


def _find_wheel_lines(obj):
    out = []
    if isinstance(obj,dict):
        if isinstance(obj.get("wheel_line"),list): out.extend([x for x in obj.get("wheel_line") if isinstance(x,dict)])
        for k,v in obj.items():
            if k != "wheel_line": out.extend(_find_wheel_lines(v))
    elif isinstance(obj,list):
        for v in obj: out.extend(_find_wheel_lines(v))
    return out


def engineering_audit(bundle, frame_records, detections, tracks, *, crop_dir=""):
    recs = _frames_from_records(frame_records); detections = detections or []
    modes = Counter(str(x.get("mode") or "unknown") for x in detections)
    def fq(x):
        w = int(x.get("car_width_px") or 0); sh = float(x.get("sharp_car") or 0)
        return bool((w >= 110 and sh >= 45.0) or (w >= 300 and sh >= 27.0))
    quality_rows = [x for x in detections if fq(x)]
    best = max(quality_rows or detections, key=lambda x:(x.get("car_width_px") or 0,x.get("sharp_car") or 0), default=None)
    car_px = int((best or {}).get("car_width_px") or 0); car_sharp = float((best or {}).get("sharp_car") or 0)
    quality_ok = bool(quality_rows); big_relax = bool(quality_rows and car_px >= 300 and car_sharp < 45)
    qreason = "" if quality_ok else ("no_car_detected" if not any((x.get("car_width_px") or 0) > 0 for x in detections) else "subject_too_small_or_blurry")
    frames = [r["frame_index"] for r in recs]; scene_cov = _scene_coverage(frames, bundle.get("scenes") or [])
    try:
        integ = VINT.audit_frame_sequence([r["path"] for r in recs])
        integrity = {k:integ.get(k) for k in ("ok","policy_version","transport","video_frame_compression","frame_count","unique_frame_hashes","risky_pair_count","exact_duplicate_pair_count","requires_independent_image_transport","action")}
        integrity["risky_pairs"] = [x for x in (integ.get("pairs") or []) if x.get("risk") == "compression_reuse_candidate"][:8]
    except Exception as e: integrity = {"ok":False,"error":str(e)[:200]}
    all_text = " ".join(str(x.get("text") or "") for x in (bundle.get("visual") or []) + (bundle.get("ocr") or []))
    scene_text = " ".join(str((x or {}).get("title") or "") + " " + str((x or {}).get("description") or "") for x in (bundle.get("scenes") or []))
    signals = {
        "parking_scene": any(k in (all_text+" "+scene_text) for k in ("停车","停车场","车位","车库","花坛","路肩")),
        "line_contact": any(k in all_text for k in ("车位线","标线","黄线","实线","轮")),
        "stopped": any(k in all_text for k in ("静止","停放","停在")),
        "lane_change": any(k in all_text for k in ("变道","并线","加塞")),
        "text_heavy": len(bundle.get("ocr") or []) >= 8,
        "long_video": float(bundle.get("duration_sec") or 0) >= 60,
    }
    policy = FP.choose_frame_policy(case={"duration_s":bundle.get("duration_sec"),"scene":scene_text}, signals=signals)
    subject_crop = None
    if crop_dir and tracks:
        top = tracks[0]; by_frame = {int(r["frame_index"]):r["path"] for r in recs if r.get("frame_index") is not None}
        path = by_frame.get(int(top.get("best_frame"))); dst = os.path.join(crop_dir,"subject_%s_%s.jpg"%(top.get("track_id"),top.get("best_frame")))
        if path and top.get("best_box"):
            try:
                got = SUBJCROP.crop_one(path, top["best_box"], dst, margin=0.18)
                if got: subject_crop = {"used":True,"track_id":top.get("track_id"),"frame_index":top.get("best_frame"),"path":got,"bbox":top.get("best_box"),"area_ratio":top.get("best_area_ratio")}
            except Exception as e: subject_crop = {"used":False,"error":str(e)[:200]}
    wheel_lines = _find_wheel_lines(bundle.get("stages") or [])
    geometry_terms = [x for x in ("车轮","轮位","车位线","分隔线","黄线","实线","通道","出入口","盲道","斑马线") if x in all_text]
    violations = bundle.get("violations") or []; returned = sorted({int(r["frame_index"]) for r in recs if r.get("frame_index") is not None})
    valid_frame_set = set(returned)
    valid_frame_set.update(int(x) for x in (bundle.get("returned_frame_indices") or []) if x is not None)
    platform_refs = []
    for sc in bundle.get("scenes") or []:
        for x in (sc.get("frame_range") or []):
            try: platform_refs.append(("scene", int(x)))
            except Exception: pass
    for ev in bundle.get("event_timeline") or []:
        try: platform_refs.append(("event", int(ev.get("frame_index"))))
        except Exception: pass
    for v in violations:
        try: platform_refs.append(("violation", int(v.get("frame_index"))))
        except Exception: pass
    invalid_refs = [{"kind":k,"frame":f} for k,f in platform_refs if valid_frame_set and f not in valid_frame_set]
    max_frame = max(returned) if returned else None; v_frames=[]; out_of_range=[]
    for v in violations:
        try: fi = int(v.get("frame_index"))
        except Exception: fi = None
        if fi is not None:
            v_frames.append(fi)
            if max_frame is not None and fi > max_frame: out_of_range.append(fi)
    facts = []
    facts.append("检测三级兜底：%d 帧中 %d 帧检出车辆；模式=%s；最大车宽 %dpx，车框清晰度 %.1f。" % (len(detections),sum(1 for x in detections if (x.get("count") or 0)>0),dict(modes),car_px,car_sharp))
    facts.append("输入质量门：%s%s；独立图片帧完整性=%s，高风险近似帧对=%s。" % ("通过" if quality_ok else "降级放行","" if quality_ok else "（%s）"%qreason,"通过" if integrity.get("ok") else "不可用",integrity.get("risky_pair_count")))
    facts.append("摘要选帧：%d 帧，平台场景覆盖 %s/%s；策略=%s，理由=%s。" % (len(recs),scene_cov.get("covered_n"),scene_cov.get("scene_n"),policy.get("mode"),policy.get("reason")))
    if subject_crop and subject_crop.get("used"): facts.append("主体裁剪：%s 最佳帧%s，面积占比 %.1f%%，用于核对车标/车轮/标线细节。" % (subject_crop.get("track_id"),subject_crop.get("frame_index"),100*float(subject_crop.get("area_ratio") or 0)))
    if wheel_lines: facts.append("几何契约：收到 %d 条结构化轮位-标线关系，可进入确定性几何核验。" % len(wheel_lines))
    elif geometry_terms: facts.append("几何契约：画面文本出现 %s，但底座未提供结构化轮位-标线关系，不自动做几何定性。" % "/".join(geometry_terms[:6]))
    vp = bundle.get("voiceprint") or {}
    if vp.get("items"):
        facts.append("声纹辅助：二值命中 %d 条、候选 %d 条、review_state=pending %d 条；needs_review 只表示需人工核，不代表复核状态，声纹不是 ASR。" % (int(vp.get("match_count") or 0), int(vp.get("candidate_count") or len(vp.get("items") or [])), int(vp.get("pending_review_count") or 0)))
    cat = bundle.get("catalog") or {}
    if cat.get("alias_matches") or cat.get("entity_matches"):
        facts.append("平台知识图谱：完成 %d 个查询，得到 %d 条别称线索、%d 条实体线索；只作内部实体消歧，不写内部背景/黑称。" % (len(cat.get("queries") or []), len(cat.get("alias_matches") or []), len(cat.get("entity_matches") or [])))
    ir = bundle.get("image_recognition") or {}
    if ir.get("matches") or ir.get("items"):
        facts.append("图像识别：demo 已合并任务级 image_recognition，命中 %d 帧 / %d 条 entry match；这是任务级端点回填，不是底座自动注入摘要。" % (int(ir.get("frame_hit_count") or 0), len(ir.get("matches") or [])))
    if invalid_refs:
        _vf = sorted(valid_frame_set) if valid_frame_set else []
        facts.append("帧号契约：以平台返回的 frames[].frame_index 为准，不假设 0/1 起点（本任务返回帧 %s–%s，共 %d 帧）；平台模型 JSON 有 %d 个越界帧引用（示例 %s），已按返回 frames 丢弃/降为线索，不作视觉证据。" % ((_vf[0], _vf[-1], len(_vf)) + (len(invalid_refs), invalid_refs[:5])))
    facts.append("处置分层：摘要与判定解耦；自动处置只认三跑多数票，任跑结果只进复核队列；两遍式默认关闭，仅作旁路实验。")
    if out_of_range: facts.append("平台违规线索存在越界帧号 %s，已标为复核线索，不作为视觉确认。" % out_of_range[:6])
    return {"version":"v11-engineering-20261228",
        "detection":{"active":True,"fallback_chain":["full_conf:0.35","low_conf:0.15","tiled_2x2:0.20"],"modes":dict(modes),"fallback_frames":sum(v for k,v in modes.items() if k in ("low_conf","tiled")),"detected_frames":sum(1 for x in detections if (x.get("count") or 0)>0),"frame_n":len(detections),"max_car_px":car_px,"best_sharp_car":car_sharp,"best_frame":(best or {}).get("frame_index"),"best_box":(best or {}).get("best_box"),"per_frame":[{k:x.get(k) for k in ("frame_index","time_s","mode","count","car_width_px","car_area_ratio","sharp_full","sharp_car","best_box")} for x in detections]},
        "quality_gate":{"ok":quality_ok,"reason":qreason,"big_car_relaxed":big_relax,"max_car_px":car_px,"best_sharp_car":car_sharp,"thresholds":{"min_car_px":110,"min_sharp":45.0,"big_car_px":300,"big_car_sharp":27.0}},
        "frame_selection":{"actual_n":len(recs),"frame_indices":frames,"shot_coverage":scene_cov,"policy":policy,"same_frame_budget_as_v10":len(recs)==12},
        "frame_integrity":integrity,"subject_crop":subject_crop or {"used":False},
        "frame_contract":{"index_semantics":"use returned frames[].frame_index; do not assume a start index; this task returns %s-%s" % ((sorted(valid_frame_set)[0], sorted(valid_frame_set)[-1]) if valid_frame_set else ("?", "?")),"valid_returned_frames":sorted(valid_frame_set),"invalid_platform_refs":invalid_refs,"action":"drop_invalid_refs_from_visual_evidence"},
        "geometry_contract":{"engine_available":True,"structured_wheel_line_n":len(wheel_lines),"geometry_terms":geometry_terms,"decision_allowed":bool(wheel_lines),"reason":"有结构化轮位-线关系才允许进入确定性几何核验"},
        "evidence_contract":{"available":True,"summary_is_decision_evidence":False,"auto_disposition_allowed":False,"review_required":True},
        "image_recognition":{"task_level_merged":bool((bundle.get("image_recognition") or {}).get("task_level")),"match_count":len((bundle.get("image_recognition") or {}).get("matches") or []),"frame_hit_count":int((bundle.get("image_recognition") or {}).get("frame_hit_count") or 0),"hit_count":len((bundle.get("image_recognition") or {}).get("items") or [])},
        "catalog":cat,
        "voiceprint":{"task_level_merged":bool(vp.get("task_level")),"query_key":vp.get("query_key"),"match_count":int(vp.get("match_count") or 0),"candidate_count":int(vp.get("candidate_count") or len(vp.get("items") or [])),"pending_review_count":int(vp.get("pending_review_count") or 0),"items":vp.get("items") or [],"note":vp.get("note")},
        "rule_layer":{"platform_violation_n":len(violations),"platform_violation_frames":sorted(set(v_frames)),"out_of_range_frames":sorted(set(out_of_range)),"auto_disposition_allowed":False,"review_required":True,"reason":"平台违规线索/摘要理解均不等于可自动处置的规则结论"},
        "decision_policy":{"summary_decision_independent":True,"auto_disposition_allowed":False,"review_required":True,"majority_vote_policy":"only_for_auto_disposition_3_runs","any_run_policy":"review_queue_only","two_pass_policy":"bypass_or_review_default_off"},
        "facts":facts}

def _source_fact(text, source, *, frame=None, time_s=None, confidence="observed", evidence=""):
    clean, gaps = normalize_conclusion_text(_compact(text,700))
    if not clean: return None, gaps
    return {"text":clean,"source":source,"frame":frame,"time_s":time_s,"confidence":confidence,"evidence":evidence}, gaps


def build_event_pack(bundle, frame_records, *, use_yolo=True, crop_dir=""):
    recs = _frames_from_records(frame_records); timeline=[]; ledger=[]; gaps=[]
    meta = bundle.get("metadata") or {}; title=str(meta.get("title") or ""); digest=str(meta.get("digest") or ""); body=str(meta.get("body") or "")
    catalog = bundle.get("catalog") or {}
    for x in (catalog.get("alias_matches") or [])[:12]:
        fact,g = _source_fact("平台知识图谱内部消歧：查询=%s，主体=%s，别名类型=%s，置信度=%s；仅用于实体消歧，不作为画面确认" % (x.get("query"), x.get("subject_name"), x.get("alias_type"), x.get("confidence")), "platform_kg_alias", confidence="internal_kg")
        gaps.extend(g)
        if fact: ledger.append(fact)
    for x in (catalog.get("entity_matches") or [])[:12]:
        fact,g = _source_fact("平台知识图谱实体：查询=%s，名称=%s，类型=%s，置信度=%s；仅用于实体消歧" % (x.get("query"), x.get("name"), x.get("node_type"), x.get("confidence")), "platform_kg_entity", confidence="internal_kg")
        gaps.extend(g)
        if fact: ledger.append(fact)
    if title or digest or body:
        facts = []
        for label,val in (("title",title),("digest",digest),("body",body)):
            if val and val not in [x[1] for x in facts]: facts.append((label,val))
        ledger.append({"kind":"metadata","source":"title_metadata","text":"；".join("%s：%s"%(k,_compact(v,240)) for k,v in facts),"frame":None,"time_s":None,"confidence":"metadata"})
    for item in bundle.get("visual") or []:
        fact,g = _source_fact(item.get("text"),"visual",frame=item.get("frame_index"),time_s=_sec(item.get("timestamp_ms"))); gaps.extend(g)
        if fact: ledger.append(fact); timeline.append(fact)
    for item in bundle.get("ocr") or []:
        fi=item.get("frame_index"); ts=_sec(item.get("timestamp_ms"))
        fact,g=_source_fact(item.get("text"),"carocr",frame=fi,time_s=ts); gaps.extend(g)
        if fact: ledger.append(fact); timeline.append(fact)
    for item in bundle.get("frame_ocr") or []:
        fi=item.get("frame_index"); ts=_sec(item.get("timestamp_ms"))
        fact,g=_source_fact(item.get("text"),"frame_ocr_carvlm",frame=fi,time_s=ts,confidence="byproduct")
        gaps.extend(g)
        if fact: ledger.append(fact); timeline.append(fact)
    for item in bundle.get("asr") or []:
        fact,g=_source_fact(item.get("text"),"asr",time_s=_sec(item.get("start_ms")),evidence="%s-%s ms"%(item.get("start_ms"),item.get("end_ms"))); gaps.extend(g)
        if fact: ledger.append(fact); timeline.append(fact)
    for scene in bundle.get("scenes") or []:
        text=(scene.get("title") or "")+("；"+str(scene.get("description")) if scene.get("description") else "")+("；"+"；".join(str(x) for x in (scene.get("key_events") or [])) if scene.get("key_events") else "")
        fact,g=_source_fact(text,"platform_scene",time_s=_sec(scene.get("start_ms")),confidence="platform_clue",evidence="scene %s-%s ms frames=%s"%(scene.get("start_ms"),scene.get("end_ms"),scene.get("frame_range"))); gaps.extend(g)
        if fact: fact["end_s"]=_sec(scene.get("end_ms")); fact["frame_range"]=scene.get("frame_range"); ledger.append(fact); timeline.append(fact)
    valid_frames = set(int(x.get("frame_index")) for x in (bundle.get("visual") or []) if x.get("frame_index") is not None)
    valid_frames.update(int(r["frame_index"]) for r in recs if r.get("frame_index") is not None)
    for ev in bundle.get("event_timeline") or []:
        raw_fi = ev.get("frame_index")
        try: fi = int(raw_fi)
        except Exception: fi = None
        frame_ok = fi is not None and (not valid_frames or fi in valid_frames)
        fact,g=_source_fact(ev.get("event"),"platform_event",frame=(fi if frame_ok else None),time_s=_sec(ev.get("time_ms")),confidence=("platform_clue" if frame_ok else "platform_clue_frame_invalid")); gaps.extend(g)
        if fact:
            if fi is not None and not frame_ok: fact["raw_frame_index"] = fi; fact["frame_ref_status"] = "out_of_range"
            ledger.append(fact); timeline.append(fact)
    for f0 in bundle.get("platform_facts") or []:
        fact,g=_source_fact(f0.get("text"),"platform_analysis",confidence="platform_clue"); gaps.extend(g)
        if fact: ledger.append(fact)
    for v in bundle.get("violations") or []:
        text="平台违规线索：主体=%s，类型=%s，证据=%s"%(v.get("subject") or "unknown",v.get("type") or "unknown",v.get("evidence") or "")
        fact,g=_source_fact(text,"platform_violation",frame=v.get("frame_index"),time_s=_sec(v.get("time_ms")),confidence="review_clue"); gaps.extend(g)
        if fact: ledger.append(fact)
    for c in bundle.get("claims_without_visual_evidence") or []:
        fact,g=_source_fact(c,"platform_claim",confidence="metadata_only"); gaps.extend(g)
        if fact: ledger.append(fact); gaps.append("平台存在无视觉证据声明："+fact["text"][:180])
    ir=bundle.get("image_recognition") or {}
    for it in ir.get("items") or []:
        fact,g=_source_fact(it.get("description") or it.get("ocr_text") or "","image_recognition",frame=it.get("image_index"),confidence="platform_image_match"); gaps.extend(g)
        if fact: ledger.append(fact)
    for mt in ir.get("matches") or []:
        text = "任务级 image_recognition 命中：参考图=%s，image_index=%s，score=%s，verdict=%s，review_state=%s" % (mt.get("entry_name") or mt.get("entry_id"), mt.get("image_index"), mt.get("score"), mt.get("verdict"), mt.get("review_state"))
        fact,g=_source_fact(text,"image_recognition_match",frame=mt.get("image_index"),confidence="platform_image_match"); gaps.extend(g)
        if fact: ledger.append(fact); timeline.append(fact)
    vp = bundle.get("voiceprint") or {}
    for x in vp.get("items") or []:
        text = "平台声纹辅助：类型=%s，参考=%s，score=%s，verdict=%s，review_state=%s，needs_review=%s；声纹不是 ASR，不用于判断说了什么" % (x.get("kind"), x.get("entry_name"), x.get("score"), x.get("verdict"), x.get("review_state"), x.get("needs_review"))
        fact,g=_source_fact(text,"platform_voiceprint",confidence="platform_voiceprint"); gaps.extend(g)
        if fact: ledger.append(fact)
    det_audit=frame_detection_audit(recs); tracks=yolo_tracks(recs,detections=det_audit) if use_yolo else []
    engineering=engineering_audit(bundle,recs,det_audit,tracks,crop_dir=crop_dir)
    engineering["frame_refs"] = [{"frame_index": int(r["frame_index"]), "time_s": r.get("time_s")} for r in recs if r.get("frame_index") is not None]
    for tr in tracks: ledger.append({"kind":"track","source":"yolo_track","text":tr["fact"],"frame":tr["first_frame"],"time_s":tr.get("start_s"),"confidence":"geometry","track":tr})
    def key(x): return (x.get("time_s") is None,x.get("time_s") if x.get("time_s") is not None else 0)
    timeline.sort(key=key); dedup=[]; seen=set()
    for x in timeline:
        k=(x.get("source"),x.get("frame"),x.get("text"))
        if k not in seen: seen.add(k); dedup.append(x)
    timeline=dedup
    all_text="\n".join(x.get("text") or "" for x in ledger)
    brand_text="\n".join([title,digest,body,str(bundle.get("platform_summary") or "")[:4000]]+[x.get("text") or "" for x in ledger if x.get("source") in ("visual","ocr","platform_analysis","platform_scene")])
    brands=brands_of(brand_text)
    loc_terms=[]; ip_loc=str(meta.get("ip_location") or "").strip()
    if ip_loc: loc_terms.append(ip_loc)
    known_places=["西安","北京","上海","广州","深圳","成都","重庆","杭州","武汉","南京","天津","郑州","长沙","苏州","青岛","济南","合肥","福州","厦门","昆明","南宁","南昌","沈阳","大连","哈尔滨","长春","石家庄","太原","兰州","西宁","银川","乌鲁木齐","拉萨","贵阳","海口","三亚","无锡","宁波"]
    loc_blob=" ".join([title,digest,body,ip_loc])
    for term in known_places:
        if term in loc_blob and term not in loc_terms: loc_terms.append(term)
    present_terms=[]
    def affirmative(term):
        for m in re.finditer(re.escape(term),all_text):
            prefix=all_text[max(0,m.start()-10):m.start()]
            if re.search(r"(无|未|没有|未见|未出现|缺少|不存在)[^。；;，,]{0,6}$",prefix): continue
            return True
        return False
    for term in OBJECT_TERMS:
        if affirmative(term) and term not in present_terms: present_terms.append(term)
    required_terms=[]
    for b in brands:
        if b not in required_terms: required_terms.append(b)
    for t in loc_terms:
        if t not in required_terms: required_terms.append(t)
    priority=["花坛","绿化带","路肩","深色大型SUV","大型SUV","白色面包车","转向灯","刹车灯","尾灯","车牌","车标","尾标","车位线","禁停标识","人行道","盲道","通道","出入口","方向盘","积雪","夜间","对向车道","相邻车道","停车场","地库","行人"]
    for t in priority+present_terms:
        if t in all_text and t not in required_terms: required_terms.append(t)
        if len(required_terms) >= 14: break
    brand_candidates=[]
    for b in bundle.get("brand_mentions") or []:
        raw=str(b.get("raw") or ""); status="suspected" if re.search(r"疑似|可能|推测|或是",raw) else ("confirmed" if b.get("evidence") else "unclear")
        ev=str(b.get("evidence") or "") or ("标题/平台品牌提及" if ("title" in raw or "body" in raw) else "未提供可见依据")
        brand_candidates.append({"brands":b.get("brands") or [],"status":status,"evidence":ev,"raw":raw})
    return {"version":"v11-event-pack-20261228","task_id":bundle.get("task_id"),"duration_s":bundle.get("duration_sec"),"metadata":{k:meta.get(k) for k in ("title","digest","body","platform_name","published_at","ip_location","author") if meta.get(k)},"timeline":timeline,"ledger":ledger,"tracks":tracks,"brand_candidates":brand_candidates,"engineering":engineering,"engineering_facts":engineering.get("facts") or [],"required_terms":required_terms[:18],"evidence_gaps":list(dict.fromkeys(gaps))[:12],"stats":{"timeline_n":len(timeline),"ledger_n":len(ledger),"track_n":len(tracks),"visual_n":len(bundle.get("visual") or []),"ocr_n":len(bundle.get("ocr") or []),"frame_ocr_n":len(bundle.get("frame_ocr") or []),"asr_n":len(bundle.get("asr") or []),"scene_n":len(bundle.get("scenes") or []),"event_n":len(bundle.get("event_timeline") or []),"violation_n":len(bundle.get("violations") or []),"claim_n":len(bundle.get("claims_without_visual_evidence") or []),"image_match_n":len((bundle.get("image_recognition") or {}).get("matches") or []),"image_frame_hit_n":int((bundle.get("image_recognition") or {}).get("frame_hit_count") or 0),"kg_alias_n":len((bundle.get("catalog") or {}).get("alias_matches") or []),"kg_entity_n":len((bundle.get("catalog") or {}).get("entity_matches") or []),"voiceprint_n":int((bundle.get("voiceprint") or {}).get("candidate_count") or 0),"voiceprint_hit_n":int((bundle.get("voiceprint") or {}).get("match_count") or 0),"voiceprint_pending_review_n":int((bundle.get("voiceprint") or {}).get("pending_review_count") or 0)}}


def pack_frame_refs(pack):
    """返回本摘要实际可引用的帧号/时间；优先用 event pack 的显式 frame_refs。"""
    eng = (pack or {}).get("engineering") or {}
    refs = eng.get("frame_refs")
    if refs:
        return [x for x in refs if isinstance(x, dict)]
    det = eng.get("detection") or {}
    refs = det.get("per_frame") or []
    if refs:
        return [{"frame_index": x.get("frame_index"), "time_s": x.get("time_s")}
                for x in refs if isinstance(x, dict) and x.get("frame_index") is not None]
    out = []
    for x in (pack or {}).get("timeline") or []:
        if x.get("frame") is not None and x.get("time_s") is not None:
            out.append({"frame_index": x.get("frame"), "time_s": x.get("time_s")})
    return out


def format_event_pack(pack, max_items=30):
    out={"version":pack.get("version"),"duration_s":pack.get("duration_s"),"metadata":pack.get("metadata") or {},"timeline":(pack.get("timeline") or [])[:max_items],"tracks":(pack.get("tracks") or [])[:8],"brand_candidates":(pack.get("brand_candidates") or [])[:12],"catalog":pack.get("catalog") or {},"voiceprint":pack.get("engineering", {}).get("voiceprint") or {},"engineering":pack.get("engineering") or {},"engineering_facts":pack.get("engineering_facts") or [],"required_terms":pack.get("required_terms") or [],"evidence_gaps":pack.get("evidence_gaps") or [],"stats":pack.get("stats") or {}}
    return json.dumps(out,ensure_ascii=False,indent=1)

def banned_hits(text):
    s=str(text or ""); hits=[x for x in BANNED_CONCLUSIONS if x in s]
    for pat in BANNED_PATTERNS: hits.extend(m.group(0) for m in re.finditer(pat,s))
    return list(dict.fromkeys(hits))


def strip_banned_conclusions(text):
    s=str(text or "")
    # 删除模板免责/法律结论整句，不替换成另一句空话。
    cleanup_patterns = [
        r"[^。！？\n]*(?:现有画面不足以确认|现有证据不足以确认|现有画面仅能确认|现有画面仅能呈现)[^。！？\n]*[。！？]?",
        r"[^。！？\n]*(?:需结合|需人工|应结合)[^。！？\n]*(?:复核|判定)[^。！？\n]*[。！？]?",
        r"[^。！？\n]*(?:不得仅凭|不构成最终结论)[^。！？\n]*[。！？]?",
        r"[^。！？\n]*(?:无违规|未发现违规|未见违规|不构成违规|不构成违停|无需处置|无需投诉|暂无需|未发现压线|无可见压线|未占用|停放规范)[^。！？\n]*[。！？]?",
        r"[^。！？\n]*(?:需补充|需要补充|由人工|人工进一步)[^。！？\n]*(?:复核|核实)[^。！？\n]*[。！？]?",
        r"[^。！？\n]*(?:不足以|无法)[^。！？\n]*(?:判定|确认)[^。！？\n]*(?:责任|违规|违法)[^。！？\n]*[。！？]?",
        r"证据缺口：[^\n]*",
        r"工程核验：[^\n]*",
    ]
    for pat in cleanup_patterns:
        s = re.sub(pat, "", s)
    for pat in BANNED_PATTERNS:
        s = re.sub(pat, "", s)
    for x in sorted(BANNED_CONCLUSIONS,key=len,reverse=True):
        if x in s: s=s.replace(x,"是否构成违规需人工复核")
    s=s.replace("需人工复核工复核","需人工复核")
    s=s.replace("也现有画面不足以确认","，现有画面不足以确认")
    s=re.sub(r"也(是否构成违规|是否违规)",r"\1",s)
    s=re.sub(r"([，,；;]\s*){2,}","，",s)
    s=re.sub(r"([，,；;]\s*){2,}","，",s)
    return s.strip()


def validate_v11_text(text, pack, *, min_chars=650, target_chars=800, declared_stages=None):
    s=str(text or "").strip(); required=[x for x in (pack.get("required_terms") or []) if x]
    def covered(term): return any(a in s for a in TERM_ALIASES.get(term,[term]))
    present=[x for x in required if covered(x)]; missing=[x for x in required if not covered(x)]; banned=banned_hits(s)
    stage_markers=["视频从","起始","起初","开始","首先","出现","随后","接着","之后","同时","驶过","最后","后续","最终","结束时","收尾","开篇","镜头切","画面切"]
    stage_count=sum(1 for x in stage_markers if x in s)
    time_spans=len(re.findall(r"(?:\d{1,2}:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?:-|–|—|至)\s*(?:\d{1,2}:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?:秒|阶段)?",s))
    after_times=len(re.findall(r"约\s*\d+(?:\.\d+)?\s*秒(?:后|时|处)?",s))
    stage_count=max(stage_count,min(8,time_spans+after_times))
    if declared_stages: stage_count=max(stage_count,int(declared_stages))
    brand_errors=[]
    grounded_brand_text=SP.frame_level_brand_text(pack)
    for b in pack.get("brand_candidates") or []:
        brands=b.get("brands") or []
        if not brands: continue
        mentioned = any(x in s for x in brands)
        grounded = any(x in grounded_brand_text for x in brands)
        if not mentioned:
            if grounded: brand_errors.append("brand_missing:"+"/".join(brands))
            continue
        if b.get("status")=="suspected":
            contexts=[]; start=0; needle=brands[0]
            while True:
                pos=s.find(needle,start)
                if pos<0: break
                contexts.append(s[max(0,pos-80):pos+220]); start=pos+len(needle)
            has_suspected=any("疑似" in c for c in contexts); has_basis=any(any(x in c for x in ("依据","特征","标题","标签","未经确认","无法确认","不可辨认")) for c in contexts)
            if not has_suspected and any(any(x in c for x in ("外形","轮廓","尾灯","标题","标签","外观")) for c in contexts): brand_errors.append("suspected_status_missing:"+"/".join(brands))
            if not has_basis: brand_errors.append("suspected_evidence_missing:"+"/".join(brands))
    errors=[]; warnings=[]
    s=EP.normalize_frame_citations(s)
    frame_refs=pack_frame_refs(pack)
    frame_errs=EP.validate_frame_citations(s,frame_refs,require=bool(frame_refs))
    citations=EP.extract_frame_citations(s)
    if frame_refs and 0<len(citations)<3: warnings.append("sparse_frame_citations:%d"%len(citations))
    if s.startswith("{") or s.startswith("```") or re.search(r'"?(what_happened|brands_models|human_summary|slots|machine_facts)"?\s*:',s): errors.append("internal_json_or_schema_leak")
    errors.extend(frame_errs)
    if len(s)<min_chars: errors.append("too_short:%d<%d"%(len(s),min_chars))
    if banned: errors.append("banned_conclusion:"+",".join(banned))
    if stage_count<4: errors.append("timeline_stage_lt4:%d"%stage_count)
    if len(missing)>1 and len(missing)/max(1,len(required))>0.12: errors.append("required_terms_missing:"+",".join(missing[:10]))
    elif missing: warnings.append("required_terms_partial:"+",".join(missing[:10]))
    errors.extend(brand_errors)
    platform_claim_markers=("平台摘要","平台分析","平台线索","平台违规","平台事件")
    if any(x in s for x in platform_claim_markers) and "平台线索称" not in s and "平台摘要称" not in s and "平台事件称" not in s: warnings.append("platform_claim_without_attribution")
    asr_items=SP.asr_facts(pack)
    if asr_items and not SP.asr_used(s,pack): warnings.append("asr_missing:%d"%len(asr_items))
    unbacked=SP.unbacked_brands(s,pack)
    if unbacked: warnings.append("brand_without_frame_evidence:"+"/".join(unbacked[:6]))
    roads=SP.road_names(s)
    if len(roads)>3: warnings.append("road_names_over_cap:%d"%len(roads))
    if SP.redundancy_pct(s)>12.0: warnings.append("high_redundancy:%.1f"%SP.redundancy_pct(s))
    contract=CG.validate_contract(s,pack)
    errors.extend(contract["errors"])
    warnings.extend(contract["warnings"])
    score=min(1.0,len(s)/float(target_chars))*35+(len(present)/max(1,len(required)))*35+min(4,stage_count)/4.0*15+(10 if not banned else 0)+(5 if not brand_errors else 0)
    return {"ok":not errors,"errors":errors,"warnings":warnings,"metrics":{"chars":len(s),"required_n":len(required),"covered_n":len(present),"coverage":round(100.0*len(present)/max(1,len(required)),1),"missing":missing,"stage_markers":stage_count,"banned":banned,"frame_ref_n":len(citations),"frame_refs":citations},"score":round(score,1)}


def engineering_summary_text(pack):
    eng=pack.get("engineering") or {}
    if not eng: return ""
    bits=[]; sel=eng.get("frame_selection") or {}; cov=sel.get("shot_coverage") or {}
    if cov.get("scene_n"): bits.append("摘要帧覆盖平台 %s/%s 个场景"%(cov.get("covered_n"),cov.get("scene_n")))
    det=eng.get("detection") or {}
    if det.get("fallback_frames"): bits.append("检测在 %s 帧启用低置信/切片兜底"%det.get("fallback_frames"))
    q=eng.get("quality_gate") or {}
    if q.get("ok"): bits.append("输入质量门通过")
    elif q: bits.append("输入质量门降级放行（%s）"%(q.get("reason") or "画质/车体像素不足"))
    integ=eng.get("frame_integrity") or {}
    if integ.get("risky_pair_count"): bits.append("%s 对近似帧进入完整性复核提示"%integ.get("risky_pair_count"))
    elif integ.get("ok"): bits.append("独立图片帧完整性检查通过")
    if (eng.get("subject_crop") or {}).get("used"): bits.append("主体裁剪图用于车标/车轮细节核对")
    kg = eng.get("catalog") or {}
    kg_n = len(kg.get("alias_matches") or []) + len(kg.get("entity_matches") or [])
    if kg_n: bits.append("平台知识图谱提供 %s 条实体消歧线索，仅用于品牌/标签归因" % kg_n)
    fc=eng.get("frame_contract") or {}
    if fc.get("invalid_platform_refs"):
        bits.append("平台模型有 %s 个越界帧引用已丢弃，不进入视觉证据" % len(fc.get("invalid_platform_refs")))
    if (eng.get("voiceprint") or {}).get("candidate_count"):
        bits.append("平台声纹二值命中 %s 条、pending review_state %s 条，只作指定人物/BGM 辅助" % ((eng.get("voiceprint") or {}).get("match_count"), (eng.get("voiceprint") or {}).get("pending_review_count")))
    if (eng.get("image_recognition") or {}).get("match_count"):
        bits.append("任务级图像识别命中 %s 帧 / %s 条 entry match，已由 demo 合并进证据" % ((eng.get("image_recognition") or {}).get("frame_hit_count"), (eng.get("image_recognition") or {}).get("match_count")))
    geom=eng.get("geometry_contract") or {}
    if geom.get("geometry_terms") and not geom.get("structured_wheel_line_n"): bits.append("轮位-标线只有文本信号、无结构化几何关系，几何定性未启用")
    dp=eng.get("decision_policy") or {}
    if dp: bits.append("本摘要不参与自动处置，自动处置只认三跑多数票，任跑结果只进复核队列")
    return "；".join(bits)+"。" if bits else ""


def compose_fallback_summary(pack, ans):
    slots=(ans or {}).get("slots") or {}
    def val(k):
        v=(slots.get(k) or {}).get("value") if isinstance(slots.get(k),dict) else slots.get(k)
        return strip_banned_conclusions(str(v or "").strip())
    parts=[val(k) for k in ("what_happened","brands_models","location","disposition") if val(k)]
    if sum(len(x) for x in parts)<650 or not EP.extract_frame_citations("。".join(parts)):
        facts=[]
        for x in pack.get("timeline") or []:
            if x.get("source") in ("visual","ocr","asr","yolo_track","platform_scene","platform_event","platform_claim"):
                t=strip_banned_conclusions(x.get("text") or "")
                fi,t_s=x.get("frame"),x.get("time_s")
                if fi is not None and t_s is not None:
                    t="帧%s（%.1fs）画面记录：%s"%(fi,float(t_s),t)
                if t and all(t[:30] not in y for y in facts): facts.append(t)
            if len(facts)>=6: break
        if facts: parts.append("按时间顺序补充画面事实："+"；".join(x[:260] for x in facts))
    # 工程核验和证据缺口保留在页面/结构化字段，不塞进人读摘要。
    s="。".join(x.rstrip("。；;") for x in parts if x)+"。"
    return EP.normalize_frame_citations(strip_banned_conclusions(s))


def pick_best_summary(candidates, pack, *, min_chars=650):
    best=None
    for cand in candidates:
        if not cand: continue
        cand=strip_banned_conclusions(cand); v=validate_v11_text(cand,pack,min_chars=min_chars)
        rank=(v["ok"],v["metrics"]["coverage"],v["metrics"]["chars"],-len(v["errors"]))
        if best is None or rank>best[0]: best=(rank,cand,v)
    if best is None: return "",{"ok":False,"errors":["no_summary"],"metrics":{}}
    return best[1],best[2]

