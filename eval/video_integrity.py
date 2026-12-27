# -*- coding: utf-8 -*-
"""输入帧完整性：防止视频帧压缩/近似去重把细小证据静默吃掉。

背景：2026-12-26 的公开逆向分析指出，多帧视频输入可能按 32x32 网格、
SSIM 差异阈值 0.05 做帧间复用；均匀色块或 1px 级位移可能整块被复用。
carvlm 当前判定链走 image_url 独立图片块，不走该视频压缩通路。本模块做三件事：
1) 每次模型调用前确认没有把独立帧误换成 video_url；
2) 对相邻帧做 32x32 分块 SSIM 体检，标出“近似但非完全相同”的高风险对；
3) 生成可复现的微差探针，供未来接入视频输入时验证提供方没有吞帧。

注意：这里只做输入可观测性，不产生业务真值，也不能替代 45 条固定集。
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Iterable, Sequence

try:
    import numpy as np
    from PIL import Image
except Exception as _e:  # pragma: no cover
    np = None
    Image = None
    _IMPORT_ERROR = _e
else:
    _IMPORT_ERROR = None


BLOCK_SIZE = 32
SSIM_DISSIMILARITY_THRESHOLD = 0.05
AUDIT_MAX_SIDE = 512
POLICY_VERSION = "frame-integrity-v1-20261227"
VIDEO_BLOCK_TYPES = {"video_url", "input_video", "video", "video_file"}
IMAGE_BLOCK_TYPES = {"image_url", "input_image", "image"}


def _require_deps() -> None:
    if np is None or Image is None:
        raise RuntimeError("video_integrity 需要 numpy + Pillow: %s" % _IMPORT_ERROR)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_gray(path: str, max_side: int = AUDIT_MAX_SIDE):
    _require_deps()
    im = Image.open(path).convert("L")
    if max_side and max(im.size) > max_side:
        r = float(max_side) / float(max(im.size))
        im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    return np.asarray(im, dtype=np.float64)


def _block_ssim(a, b) -> float:
    """单块 SSIM；a/b 为同尺寸二维数组。"""
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    ux = float(a.mean())
    uy = float(b.mean())
    vx = float(a.var())
    vy = float(b.var())
    cov = float(((a - ux) * (b - uy)).mean())
    num = (2.0 * ux * uy + c1) * (2.0 * cov + c2)
    den = (ux * ux + uy * uy + c1) * (vx + vy + c2)
    if den == 0:
        return 1.0
    return max(-1.0, min(1.0, num / den))


def blockwise_ssim_dissimilarity(a, b, block_size: int = BLOCK_SIZE) -> dict:
    """返回逐块 1-SSIM 统计；以文章给出的 0.05 为默认警戒线。"""
    _require_deps()
    if a.shape != b.shape:
        raise ValueError("frame shape mismatch: %r vs %r" % (a.shape, b.shape))
    h, w = a.shape
    vals = []
    for y in range(0, h, block_size):
        for x in range(0, w, block_size):
            aa = a[y:y + block_size, x:x + block_size]
            bb = b[y:y + block_size, x:x + block_size]
            if aa.size:
                vals.append(max(0.0, 1.0 - _block_ssim(aa, bb)))
    arr = np.asarray(vals, dtype=np.float64)
    return {
        "blocks": int(arr.size),
        "max_dissimilarity": round(float(arr.max()), 6) if arr.size else 0.0,
        "mean_dissimilarity": round(float(arr.mean()), 6) if arr.size else 0.0,
        "changed_blocks_over_threshold": int((arr > SSIM_DISSIMILARITY_THRESHOLD).sum()),
    }


def compare_frame_pair(path_a: str, path_b: str, max_side: int = AUDIT_MAX_SIDE) -> dict:
    _require_deps()
    ha = sha256_file(path_a)
    hb = sha256_file(path_b)
    rec = {
        "a": os.path.basename(path_a),
        "b": os.path.basename(path_b),
        "sha256_a": ha,
        "sha256_b": hb,
        "exact_identical": bool(ha == hb),
    }
    if ha == hb:
        rec.update({"blocks": 0, "max_dissimilarity": 0.0, "mean_dissimilarity": 0.0,
                    "changed_blocks_over_threshold": 0, "risk": "identical"})
        return rec
    a = _load_gray(path_a, max_side=max_side)
    b = _load_gray(path_b, max_side=max_side)
    if a.shape != b.shape:
        b_img = Image.fromarray(b.astype(np.uint8))
        b_img = b_img.resize((a.shape[1], a.shape[0]), Image.LANCZOS)
        b = np.asarray(b_img, dtype=np.float64)
    rec.update(blockwise_ssim_dissimilarity(a, b))
    rec["risk"] = (
        "compression_reuse_candidate"
        if rec["max_dissimilarity"] <= SSIM_DISSIMILARITY_THRESHOLD
        else "material_change"
    )
    return rec


def audit_frame_sequence(paths: Sequence[str], max_side: int = AUDIT_MAX_SIDE) -> dict:
    """审计一组独立图片输入。高风险对只提示，不自动删帧。"""
    _require_deps()
    pairs = []
    for i in range(max(0, len(paths) - 1)):
        try:
            pairs.append(compare_frame_pair(paths[i], paths[i + 1], max_side=max_side))
        except Exception as e:
            pairs.append({"a": os.path.basename(paths[i]), "b": os.path.basename(paths[i + 1]),
                          "error": str(e)[:200], "risk": "unavailable"})
    risky = [x for x in pairs if x.get("risk") == "compression_reuse_candidate"]
    exact = [x for x in pairs if x.get("exact_identical")]
    return {
        "ok": not any(x.get("risk") == "unavailable" for x in pairs),
        "policy_version": POLICY_VERSION,
        "transport": "independent_image_urls",
        "video_frame_compression": "not_applicable",
        "frame_count": len(paths),
        "unique_frame_hashes": len({sha256_file(p) for p in paths}),
        "block_size": BLOCK_SIZE,
        "ssim_dissimilarity_threshold": SSIM_DISSIMILARITY_THRESHOLD,
        "pairs": pairs,
        "risky_pair_count": len(risky),
        "exact_duplicate_pair_count": len(exact),
        "requires_independent_image_transport": True,
        "action": ("保留全部独立图片块；禁止把本组帧改成 video_url/视频容器；高风险对进人工复核提示"
                   if risky else "当前独立图片块输入，无需额外处理"),
    }


def _walk_content_blocks(obj: Any):
    if isinstance(obj, dict):
        t = obj.get("type")
        if isinstance(t, str):
            yield obj
        for v in obj.values():
            yield from _walk_content_blocks(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_content_blocks(v)


def audit_messages(messages: Iterable[dict]) -> dict:
    """检查 OpenAI 兼容 messages 是否仍是独立图片块，而不是视频输入。"""
    image_blocks = 0
    video_blocks = 0
    text_blocks = 0
    data_url_images = 0
    unknown_types = set()
    for block in _walk_content_blocks(list(messages or [])):
        t = str(block.get("type") or "")
        if t in VIDEO_BLOCK_TYPES:
            video_blocks += 1
        elif t in IMAGE_BLOCK_TYPES:
            image_blocks += 1
            iu = block.get("image_url") or {}
            url = iu.get("url") if isinstance(iu, dict) else ""
            if isinstance(url, str) and url.startswith("data:image/"):
                data_url_images += 1
        elif t == "text":
            text_blocks += 1
        elif t:
            unknown_types.add(t)
    safe = video_blocks == 0
    return {
        "policy_version": POLICY_VERSION,
        "safe": safe,
        "transport": ("independent_image_blocks" if image_blocks and not video_blocks
                      else "video_blocks_detected" if video_blocks else "text_only"),
        "image_blocks": image_blocks,
        "data_url_images": data_url_images,
        "video_blocks": video_blocks,
        "text_blocks": text_blocks,
        "unknown_content_types": sorted(unknown_types),
        "video_frame_compression": "forbidden_without_explicit_provider_control",
    }


def enforce_safe_frame_transport(messages: Iterable[dict]) -> dict:
    audit = audit_messages(messages)
    if not audit["safe"]:
        raise RuntimeError(
            "检测到 video_url/视频输入；当前验收链要求独立 image_url 帧块。"
            "如必须使用视频输入，先显式关闭提供方帧压缩并把分块 SSIM/吞帧探针跑通。"
        )
    return audit


def build_subtle_change_probe(out_dir: str) -> dict:
    """生成离线微差探针：对齐色块应判高风险，位移 1px 应判有实质变化。"""
    _require_deps()
    os.makedirs(out_dir, exist_ok=True)
    side = 256
    base = np.full((side, side), 80, dtype=np.uint8)
    aligned = base.copy()
    aligned[64:128, 64:128] = 110
    shifted = base.copy()
    shifted[65:129, 65:129] = 110
    files = {}
    for name, arr in (("base.png", base), ("aligned.png", aligned), ("shifted_1px.png", shifted)):
        path = os.path.join(out_dir, name)
        Image.fromarray(arr, mode="L").save(path)
        files[name] = path
    manifest = {
        "policy_version": POLICY_VERSION,
        "purpose": "验证多帧输入不会因 32x32 分块 SSIM 复用吞掉细小色块变化",
        "expected": {
            "base_vs_aligned": "compression_reuse_candidate",
            "base_vs_shifted_1px": "material_change",
        },
        "files": {k: os.path.basename(v) for k, v in files.items()},
    }
    manifest_path = os.path.join(out_dir, "probe_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    manifest["manifest_path"] = manifest_path
    manifest["paths"] = files
    return manifest


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="帧完整性 / 视频压缩风险审计")
    ap.add_argument("images", nargs="*", help="按时间顺序的帧图片")
    ap.add_argument("--build-probe", default="", help="生成微差探针到指定目录")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.build_probe:
        out = build_subtle_change_probe(args.build_probe)
    elif len(args.images) >= 2:
        out = audit_frame_sequence(args.images)
    else:
        ap.error("需要至少 2 张帧，或 --build-probe DIR")
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else out)
    return 0 if out.get("ok", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
