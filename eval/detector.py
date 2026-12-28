# -*- coding: utf-8 -*-
"""YOLOv5n ONNX 轻量检测器：只用来找车框，给车标 ROI 提供裁剪区域。"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

MODEL = os.environ.get('YOLO_ONNX', os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), '.yolo', 'yolov5n.onnx'))
CAR_CLASSES = {2: 'car', 5: 'bus', 7: 'truck'}
CONF, IOU = 0.35, 0.45

_sess = None


def _session():
    global _sess
    if _sess is None:
        import onnxruntime as ort
        _sess = ort.InferenceSession(MODEL, providers=['CPUExecutionProvider'])
    return _sess


def _letterbox(im, size=640):
    w, h = im.size
    r = min(size / w, size / h)
    nw, nh = int(round(w * r)), int(round(h * r))
    canvas = Image.new('RGB', (size, size), (114, 114, 114))
    canvas.paste(im.resize((nw, nh), Image.BILINEAR), ((size - nw) // 2, (size - nh) // 2))
    arr = np.asarray(canvas, dtype=np.float16) / 255.0
    return arr.transpose(2, 0, 1)[None], r, (size - nw) // 2, (size - nh) // 2


def _nms(boxes, scores, iou_thr=IOU):
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
        yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
        yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        ovr = inter / (
            (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
            + (boxes[order[1:], 2] - boxes[order[1:], 0]) * (boxes[order[1:], 3] - boxes[order[1:], 1])
            - inter + 1e-9)
        order = order[1:][ovr <= iou_thr]
    return keep


def detect(path):
    """返回 [(x1, y1, x2, y2, score, cls_name)]，坐标为原图像素。"""
    im = Image.open(path).convert('RGB')
    x, r, dx, dy = _letterbox(im)
    out = _session().run(None, {'images': x})[0]
    pred = np.asarray(out[0], dtype=np.float32)
    if pred.shape[1] == 85:
        boxes_xywh = pred[:, :4]
        obj = pred[:, 4]
        cls_scores = pred[:, 5:]
    else:
        return []
    cls_id = cls_scores.argmax(1)
    conf = obj * cls_scores[np.arange(len(cls_id)), cls_id]
    m = conf > CONF
    if not m.any():
        return []
    b, c, s = boxes_xywh[m], cls_id[m], conf[m]
    xy = np.empty_like(b)
    xy[:, 0] = b[:, 0] - b[:, 2] / 2
    xy[:, 1] = b[:, 1] - b[:, 3] / 2
    xy[:, 2] = b[:, 0] + b[:, 2] / 2
    xy[:, 3] = b[:, 1] + b[:, 3] / 2
    res = []
    for k in np.unique(c):
        idx = np.where(c == k)[0]
        for j in _nms(xy[idx], s[idx]):
            x1, y1, x2, y2 = xy[idx][j]
            res.append(((x1 - dx) / r, (y1 - dy) / r, (x2 - dx) / r, (y2 - dy) / r,
                        float(s[idx][j]), CAR_CLASSES.get(int(k), str(int(k)))))
    return res


def biggest_car(path, margin=0.18):
    """找画面里最大的车，返回 (crop_path, score) 或 (None, 0)。"""
    boxes = [b for b in detect(path) if b[5] in CAR_CLASSES.values()]
    if not boxes:
        return None, 0.0
    x1, y1, x2, y2, score, _ = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    im = Image.open(path).convert('RGB')
    W, H = im.size
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    box = (max(0, int(x1 - mx)), max(0, int(y1 - my)), min(W, int(x2 + mx)), min(H, int(y2 + my)))
    if box[2] - box[0] < 60 or box[3] - box[1] < 60:
        return None, score
    return box, score

def detect_robust_meta(path, conf_low=0.15, tiles=2, tile_conf=0.2):
    """三级兜底检测，并返回本次实际走的兜底级别。

    级别：
      full_conf  整帧 0.35 命中；
      low_conf   整帧降到 0.15 才命中；
      tiled      整帧仍无，2x2 切片 0.20 命中；
      none       三级均无。
    返回 (detections, meta)。detections 格式同 detect()。
    """
    import tempfile
    from PIL import Image as _Image
    global CONF

    got = [d for d in detect(path) if d[5] in ("car", "bus", "truck")]
    if got:
        return got, {"mode": "full_conf", "conf": CONF, "tiles": 0, "raw_count": len(got)}
    old = CONF
    try:
        CONF = conf_low
        got = [d for d in detect(path) if d[5] in ("car", "bus", "truck")]
        if got:
            return got, {"mode": "low_conf", "conf": conf_low, "tiles": 0, "raw_count": len(got)}
        CONF = tile_conf
        im = _Image.open(path).convert("RGB")
        W, H = im.size
        out = []
        tile_errors = 0
        with tempfile.TemporaryDirectory() as td:
            for gy in range(tiles):
                for gx in range(tiles):
                    pad_x = int(W / tiles * 0.2)
                    pad_y = int(H / tiles * 0.2)
                    x0 = max(0, int(gx * W / tiles) - pad_x)
                    y0 = max(0, int(gy * H / tiles) - pad_y)
                    x1 = min(W, int((gx + 1) * W / tiles) + pad_x)
                    y1 = min(H, int((gy + 1) * H / tiles) + pad_y)
                    if x1 - x0 < 8 or y1 - y0 < 8:
                        continue
                    tmp = os.path.join(td, "t_%d_%d.jpg" % (gx, gy))
                    im.crop((x0, y0, x1, y1)).save(tmp, quality=95)
                    try:
                        for bx1, by1, bx2, by2, sc, cls in detect(tmp):
                            if cls in ("car", "bus", "truck"):
                                out.append((bx1 + x0, by1 + y0, bx2 + x0, by2 + y0, sc, cls))
                    except Exception:
                        tile_errors += 1
        return out, {"mode": "tiled" if out else "none", "conf": tile_conf, "tiles": tiles * tiles,
                     "raw_count": len(out), "tile_errors": tile_errors}
    finally:
        CONF = old


def detect_robust(path, conf_low=0.15, tiles=2, tile_conf=0.2):
    """兼容旧调用：只返回三级兜底后的检测框。"""
    return detect_robust_meta(path, conf_low=conf_low, tiles=tiles, tile_conf=tile_conf)[0]
