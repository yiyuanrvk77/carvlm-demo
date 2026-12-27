# -*- coding: utf-8 -*-
"""用当前固定集缓存帧重新生成 45 条模型摘要，不跑违规判定。"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import eval_policy as EP  # noqa: E402
import prompts as P  # noqa: E402
import video_integrity as VINT  # noqa: E402
from model import call as model_call, data_url  # noqa: E402


def parse_json(text):
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].lstrip()
    start = raw.find("{")
    if start < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def frame_files(frames_dir):
    out = []
    for ext in ("*.jpg", "*.jpeg", "*.png"):
        out.extend(glob.glob(os.path.join(frames_dir, ext)))
    return sorted(out)


def evenly_pick(paths, n):
    if not paths:
        return []
    n = min(max(1, int(n)), len(paths))
    if n == 1:
        return [paths[0]]
    idx = sorted({round(j * (len(paths) - 1) / (n - 1)) for j in range(n)})
    return [paths[i] for i in idx if i < len(paths)]


def load_cases():
    with open(os.path.join(HERE, "fixed_cases_45.json"), encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    with open(os.path.join(ROOT, "_fx45v4.json"), encoding="utf-8") as f:
        fx = {x["id"]: x for x in json.load(f)}
    out = []
    for c in cases:
        row = dict(c)
        row["frames_dir"] = (fx.get(c["id"]) or {}).get("frames_dir") or ""
        out.append(row)
    return out


def make_record(case, args):
    t0 = time.time()
    cid = case["id"]
    paths = frame_files(case.get("frames_dir") or "")
    picked = evenly_pick(paths, args.summary_frames)
    if not picked:
        return {"id": cid, "title": case.get("title", ""), "status": "no_frames",
                "reason": "cached frames missing", "frames": 0}
    payload_frames = [(i + 1, float(i), data_url(path, args.max_side)) for i, path in enumerate(picked)]
    msgs = P.build_summary_messages(
        payload_frames,
        ocr_text=str(case.get("ocr") or ""),
        audio_text=str(case.get("audio_text") or case.get("asr") or ""),
        title_text=str(case.get("title") or ""),
        platform_meta=str(case.get("platform_meta") or ""),
    )
    r = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url,
                   thinking_disabled=not args.thinking, max_tokens=args.max_tokens)
    ans = parse_json(r.get("text") or "")
    # 与 run.py::run_summary_pass 保持一致：先把提示词要求的扁平四槽
    # 转成内部 slots 对象，再做 normalize / validation。
    if not isinstance(ans.get("slots"), dict):
        src_map = ans.get("sources") if isinstance(ans.get("sources"), dict) else {}
        built = {}
        for k in EP.SUMMARY_SLOTS:
            v = ans.get(k)
            if isinstance(v, str) and v.strip():
                srcs = src_map.get(k) if isinstance(src_map.get(k), list) else ["visual"]
                built[k] = {"value": v, "sources": srcs}
        if built:
            ans["slots"] = built
    else:
        slots_in = ans["slots"]
        fallback_src = slots_in.get("sources") if isinstance(slots_in.get("sources"), list) else ["visual"]
        for k in list(EP.SUMMARY_SLOTS):
            v = slots_in.get(k)
            if isinstance(v, str):
                slots_in[k] = {"value": v, "sources": fallback_src}
    ans = EP.normalize_summary_packet(ans)
    errs = EP.validate_summary_packet(ans, human=True)
    try:
        integrity = VINT.audit_frame_sequence(picked)
    except Exception as e:
        integrity = {"ok": False, "error": str(e)[:200]}
    summary = {
        "slots": ans.get("slots") or {},
        "machine_facts": ans.get("machine_facts") or [],
        "human_summary": str(ans.get("human_summary") or ""),
        "validation_errors": errs,
        "frames": len(payload_frames),
        "frame_source": "cached_even",
        "s": round(time.time() - t0, 2),
        "tokens": r.get("total_tokens"),
        "finish_reason": r.get("finish_reason"),
        "raw_text": (r.get("text") or "")[:8000],
        "input_integrity": integrity,
    }
    return {
        "id": cid,
        "title": case.get("title", ""),
        "status": "ok",
        "stage": "summary_only",
        "model": args.model,
        "temperature": 0,
        "thinking": "disabled",
        "prompt_template": P.TEMPLATE_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "total_s": round(time.time() - t0, 2),
        "total_tokens": r.get("total_tokens"),
        "frame_files": [os.path.basename(x) for x in picked],
        "all_frame_count": len(paths),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="重新生成 45 条模型摘要")
    ap.add_argument("--out", default=os.path.join(HERE, "results_sum45_new"))
    ap.add_argument("--model", default="doubao-seed-2-1-lite")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--base-url", default="https://maas.zhiruicx.com/token/v1")
    ap.add_argument("--summary-frames", type=int, default=12)
    ap.add_argument("--max-side", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--thinking", action="store_true")
    args = ap.parse_args(argv)
    args.api_key = args.api_key or os.environ.get("ARK_API_KEY", "")
    if not args.api_key:
        print("缺少 ARK_API_KEY（或 --api-key）", file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, "results.jsonl")
    existing = {}
    if os.path.exists(out_path):
        for line in io.open(out_path, encoding="utf-8"):
            try:
                r = json.loads(line)
                if r.get("id"):
                    existing[r["id"]] = r
            except Exception:
                pass
    cases = load_cases()
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]
    if args.limit:
        cases = cases[:args.limit]
    todo = [c for c in cases if c["id"] not in existing]
    print("summaries: total=%d existing=%d todo=%d workers=%d" % (len(cases), len(existing), len(todo), args.workers))
    lock = threading.Lock()
    written = []
    errors = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(make_record, c, args): c for c in todo}
        for fut in as_completed(futs):
            c = futs[fut]
            try:
                r = fut.result()
            except Exception as e:
                r = {"id": c["id"], "title": c.get("title", ""), "status": "error", "reason": str(e)[:300]}
            with lock:
                with io.open(out_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                written.append(r)
                print("%s %s frames=%s tokens=%s" % (r.get("id"), r.get("status"), r.get("summary", {}).get("frames", r.get("frames")), r.get("total_tokens", "")), flush=True)
    # Sort the JSONL by fixed-set order and de-duplicate by id.
    order = {c["id"]: i for i, c in enumerate(load_cases())}
    merged = dict(existing)
    for r in written:
        merged[r.get("id")] = r
    ordered = sorted(merged.values(), key=lambda x: order.get(x.get("id"), 9999))
    with io.open(out_path, "w", encoding="utf-8") as f:
        for r in ordered:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = [r for r in ordered if r.get("status") == "ok" and (r.get("summary") or {}).get("human_summary")]
    print("done ok=%d / %d -> %s" % (len(ok), len(ordered), out_path))
    return 0 if len(ok) >= len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
