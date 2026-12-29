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
import platform_evidence as PEV  # noqa: E402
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


def sanitize_human_summary(text):
    """保留合法的“帧N（X.Xs）”，只清理内部字段名和旧式裸帧号。"""
    s = str(text or "").strip()
    s = EP.normalize_frame_citations(s)
    # 先占位保护合法引用：裸帧号正则里的“帧\s*\d+”会为了绕过否定预查而回退一位，
    # 把多位数帧号截断（帧10（10.67s）→ 部分画面0（10.67s）），所以先换成占位符，
    # 清理完再原样还原。
    keep: list[str] = []

    def _stash(match):
        keep.append(match.group(0))
        return "\x00%d\x00" % (len(keep) - 1)

    s = EP.FRAME_CITATION_RE.sub(_stash, s)
    # 旧式“第 N 帧”、裸“帧 N”、内部字段名统一清理；合法引用前面已经格式化为“帧N（X.Xs）”。
    s = s.replace("跨帧", "连续画面").replace("逐帧", "连续画面").replace("帧间", "画面之间")
    s = s.replace("所有帧内", "所有画面内").replace("帧内", "画面内").replace("帧中", "画面中").replace("帧上", "画面上").replace("每帧", "每个画面").replace("该帧", "该画面")
    s = re.sub(r"第\s*\d+\s*帧", "部分画面", s)
    s = re.sub(r"帧\s*\d+", "部分画面", s)
    s = re.sub(r"\b(required_terms|event_pack|timeline_narrative|machine_facts|what_happened|brands_models|disposition|frame_index|quote)\b", "可核验事实", s, flags=re.I)
    s = s.replace("可核验事实 中的", "当前画面与平台线索中").replace("可核验事实中的", "当前画面与平台线索中")
    s = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], s)
    return s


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


def _canonical_frames(case, args):
    """返回 ([(frame_index,time_s,path)], frame_source, bundle)。优先平台帧，缺失时走 media 原片。"""
    bundle = {}
    if args.use_platform and case.get("maas_task") and args.maas_ak:
        try:
            bundle = PEV.build_evidence_bundle(case["maas_task"], args.maas_ak)
        except Exception as e:
            bundle = {"error": str(e)[:200]}
    cached = frame_files(case.get("frames_dir") or "")
    platform_n = int(bundle.get("returned_frame_count") or 0)
    if cached and (not platform_n or len(cached) == platform_n):
        picked_idx = evenly_pick(list(range(len(cached))), args.summary_frames)
        times = {x.get("frame_index"): x.get("timestamp_ms") for x in (bundle.get("visual") or [])}
        return [(i, float(times.get(i) or 0) / 1000.0, cached[i]) for i in picked_idx], "cached_even", bundle
    if args.use_platform and case.get("maas_task") and args.maas_ak:
        outdir = os.path.join(args.out, "frames", case["id"])
        got, source, live = PEV.download_task_frames(case["maas_task"], args.maas_ak, outdir, n=args.summary_frames)
        if got:
            picked = evenly_pick(got, args.summary_frames)
            times = {x.get("frame_index"): x.get("timestamp_ms") for x in (live.get("visual") or [])}
            return [(idx, float(times.get(idx) or 0) / 1000.0, path) for idx, path in picked], source, live
    if cached:
        picked_idx = evenly_pick(list(range(len(cached))), args.summary_frames)
        return [(i, 0.0, cached[i]) for i in picked_idx], "cached_even_no_platform", bundle
    return [], "no_frames", bundle


def make_record(case, args):
    t0 = time.time()
    cid = case["id"]
    picked, frame_source, bundle = _canonical_frames(case, args)
    if not picked:
        return {"id": cid, "title": case.get("title", ""), "status": "no_frames",
                "reason": "no platform frames and media extraction failed", "frames": 0,
                "platform_evidence": {"error": bundle.get("error") or bundle.get("stage_error") or ""}}
    payload_frames = [(no, t, data_url(path, args.max_side)) for no, t, path in picked]
    evidence_block = PEV.format_evidence_block(bundle) if bundle and not bundle.get("error") else ""
    meta = bundle.get("metadata") or {}
    ocr_items = bundle.get("ocr") or []
    asr_items = bundle.get("asr") or []
    ocr_text = "\n".join("[ocr] 帧%s: %s" % (x.get("frame_index"), str(x.get("text") or "")[:240]) for x in ocr_items[:20])
    audio_text = "\n".join("[asr] %s-%sms: %s" % (x.get("start_ms"), x.get("end_ms"), str(x.get("text") or "")[:240]) for x in asr_items[:12])
    title_text = str(meta.get("title") or case.get("title") or "")
    platform_meta = json.dumps({k: meta.get(k) for k in ("platform_name", "published_at", "ip_location", "author", "digest", "body") if meta.get(k)}, ensure_ascii=False)
    msgs = P.build_summary_messages(
        payload_frames,
        ocr_text=ocr_text,
        audio_text=audio_text,
        title_text=title_text,
        platform_meta=platform_meta,
        evidence_block=evidence_block,
        dense=bool(getattr(args, "dense_summary", True)),
    )
    r = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url,
                   thinking_disabled=not args.thinking, max_tokens=args.max_tokens)
    ans = parse_json(r.get("text") or "")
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
    ans["human_summary"] = sanitize_human_summary(ans.get("human_summary"))
    errs = EP.validate_summary_packet(ans, human=True)
    try:
        integrity = VINT.audit_frame_sequence([p for _, _, p in picked])
    except Exception as e:
        integrity = {"ok": False, "error": str(e)[:200]}
    summary = {
        "slots": ans.get("slots") or {},
        "machine_facts": ans.get("machine_facts") or [],
        "human_summary": str(ans.get("human_summary") or ""),
        "validation_errors": errs,
        "frames": len(payload_frames),
        "frame_source": frame_source,
        "s": round(time.time() - t0, 2),
        "tokens": r.get("total_tokens"),
        "finish_reason": r.get("finish_reason"),
        "raw_text": (r.get("text") or "")[:8000],
        "input_integrity": integrity,
    }
    pe_summary = {k: bundle.get(k) for k in ("task_id", "strategy_id", "status", "task_stages", "channels", "media", "returned_frame_count", "frame_count_reported", "frame_hard_limit", "frames_may_be_truncated", "brand_mentions") if bundle.get(k) is not None}
    pe_summary["visual_count"] = len(bundle.get("visual") or [])
    pe_summary["ocr_count"] = len(bundle.get("ocr") or [])
    pe_summary["asr_count"] = len(bundle.get("asr") or [])
    pe_summary["platform_summary_chars"] = len(bundle.get("platform_summary") or "")
    pe_summary["platform_fact_count"] = len(bundle.get("platform_facts") or [])
    pe_summary["event_timeline_count"] = len(bundle.get("event_timeline") or [])
    pe_summary["violation_count"] = len(bundle.get("violations") or [])
    pe_summary["claims_count"] = len(bundle.get("claims_without_visual_evidence") or [])
    pe_summary["image_recognition_count"] = len(((bundle.get("image_recognition") or {}).get("items") or []))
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
        "platform_evidence": pe_summary,
        "total_s": round(time.time() - t0, 2),
        "total_tokens": r.get("total_tokens"),
        "frame_files": [os.path.basename(x[2]) for x in picked],
        "all_frame_count": len(frame_files(case.get("frames_dir") or "")),
    }

def main(argv=None):
    ap = argparse.ArgumentParser(description="重新生成 45 条模型摘要")
    ap.add_argument("--out", default=os.path.join(HERE, "results_sum45_new"))
    ap.add_argument("--model", default="doubao-seed-2-1-lite")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--maas-ak", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--use-platform", dest="use_platform", action="store_true", default=True)
    ap.add_argument("--no-platform", dest="use_platform", action="store_false")
    ap.add_argument("--base-url", default="https://maas.zhiruicx.com/token/v1")
    ap.add_argument("--summary-frames", type=int, default=12)
    ap.add_argument("--max-side", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--thinking", action="store_true")
    ap.add_argument("--dense-summary", dest="dense_summary", action="store_true", default=True)
    ap.add_argument("--no-dense-summary", dest="dense_summary", action="store_false")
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
