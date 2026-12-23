# -*- coding: utf-8 -*-
"""模型调用：OpenAI 兼容的 /chat/completions（默认火山方舟）。

没有 key 时用 --mock：不联网，返回结构化占位结果，token 数按帧数估算，
报告里会显式标注 MOCK，不能当结论。
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_BASE = os.environ.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
DEFAULT_MODEL = os.environ.get("ARK_MODEL", "doubao-seed-2-1-lite")


def data_url(path: str, max_side: int = 0) -> str:
    """图片转 data URL；max_side>0 时先等比缩到长边不超过该值（省 token）。"""
    if max_side and max_side > 0:
        try:
            from PIL import Image
            import io
            im = Image.open(path).convert("RGB")
            if max(im.size) > max_side:
                r = max_side / float(max(im.size))
                im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=80)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            pass
    with open(path, "rb") as f:
        b = base64.b64encode(f.read()).decode()
    return "data:image/jpeg;base64," + b


def call(messages, model: str = DEFAULT_MODEL, api_key: str = "", base_url: str = DEFAULT_BASE,
         timeout: int = 120, thinking_disabled: bool = True, max_tokens: int = 1200) -> dict:
    key = api_key or os.environ.get("ARK_API_KEY", "")
    if not key:
        raise RuntimeError("缺少 ARK_API_KEY（或用 --mock）")
    payload = {"model": model, "messages": messages, "temperature": 0, "max_tokens": int(max_tokens or 1200)}
    if thinking_disabled:
        payload["thinking"] = {"type": "disabled"}
    body = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError("模型调用失败 %s: %s" % (e.code, e.read().decode()[:400]))
    latency = time.time() - t0
    usage = payload.get("usage", {}) or {}
    text = payload["choices"][0]["message"]["content"]
    return {"text": text, "latency_s": round(latency, 2),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "finish_reason": payload["choices"][0].get("finish_reason")}


def mock(frames_count: int, ocr_chars: int = 0) -> dict:
    """离线占位：不产生任何真实结论。"""
    pt = 900 + frames_count * 210 + int(ocr_chars * 0.6)
    ct = 180
    return {"text": json.dumps({
        "subject": {"present": "unknown", "brand": "unknown", "brand_evidence": "mock"},
        "scene": "unknown", "facts": [], "geometry": {"slot_lines_visible": False,
        "wheels_visible": False, "boundary_relation": "unknown"},
        "confidence": 0, "unknown_reasons": ["MOCK 模式，未真实调用模型"]}, ensure_ascii=False),
        "latency_s": 0.0, "prompt_tokens": pt, "completion_tokens": ct,
        "total_tokens": pt + ct, "mock": True}