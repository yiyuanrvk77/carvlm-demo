# -*- coding: utf-8 -*-
"""v11 高密度视频摘要：事实包 → 时序摘要 → 质检 → 缺项修复。

与 v10 的区别：
  - 输入不再只是压缩后的证据文本，而是带时间线、YOLO track、证据缺口的 v11 event pack；
  - 输出必须通过长度、时间阶段、必含事实、品牌不确定性和越权结论校验；
  - 未通过时先对模型做一次带质检错误的修复，再用确定性兜底；
  - 只跑固定集子集做 A/B smoke，不冒充全量指标。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import catalog_evidence as CATALOG  # noqa: E402
import eval_policy as EP  # noqa: E402
import platform_evidence as PEV  # noqa: E402
import prompts as P  # noqa: E402
import summary_postprocess as SP  # noqa: E402
import refresh_summaries as R  # noqa: E402
import video_evidence as VE  # noqa: E402
import video_integrity as VINT  # noqa: E402
from model import call as model_call, data_url  # noqa: E402


def load_cases():
    with open(os.path.join(HERE, "fixed_cases_45.json"), encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    with open(os.path.join(ROOT, "_fx45v7.json"), encoding="utf-8") as f:
        fx = {x["id"]: x for x in json.load(f)}
    out = []
    for c in cases:
        row = dict(c)
        row["frames_dir"] = (fx.get(c["id"]) or {}).get("frames_dir") or ""
        row["old_summary"] = (fx.get(c["id"]) or {}).get("summary_full") or ""
        out.append(row)
    return out


def normalize_ans(ans, primary_text=""):
    ans = ans if isinstance(ans, dict) else {}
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
    hv = ans.get("human_summary")
    if isinstance(hv, dict):
        hv = hv.get("human_summary") or hv.get("text") or ""
    hv = str(hv or "").strip()
    if hv.startswith("{") or hv.startswith("```") or ("\"what_happened\"" in hv and "\"human_summary\"" in hv):
        hv = ""
    ans["human_summary"] = hv
    ans = EP.normalize_summary_packet(ans)
    ans["human_summary"] = EP.normalize_frame_citations(VE.strip_banned_conclusions(R.sanitize_human_summary(ans.get("human_summary"))))
    for k, item in (ans.get("slots") or {}).items():
        if isinstance(item, dict):
            item["value"] = VE.strip_banned_conclusions(str(item.get("value") or ""))
    return ans


def call_summary(messages, args, *, label="primary"):
    r = model_call(messages, model=args.model, api_key=args.api_key, base_url=args.base_url,
                   thinking_disabled=not args.thinking, max_tokens=args.max_tokens)
    ans = normalize_ans(R.parse_json(r.get("text") or ""), r.get("text") or "")
    return ans, r, label


def canonical_frames_v11(case, args):
    """平台帧优先；按 scenes.frame_range 镜头选帧，同一帧预算内补均匀帧。"""
    bundle = {}
    if args.use_platform and case.get("maas_task") and args.maas_ak:
        try:
            bundle = PEV.build_evidence_bundle(case["maas_task"], args.maas_ak)
        except Exception as e:
            bundle = {"error": str(e)[:200]}
    times = {x.get("frame_index"): x.get("timestamp_ms") for x in (bundle.get("visual") or [])}
    cached = R.frame_files(case.get("frames_dir") or "")
    platform_n = int(bundle.get("returned_frame_count") or 0)
    records = []
    source = ""
    if cached and (not platform_n or len(cached) == platform_n):
        records = [(i, float(times.get(i) or 0) / 1000.0, p) for i, p in enumerate(cached)]
        source = "cached"
    elif args.use_platform and case.get("maas_task") and args.maas_ak:
        outdir = os.path.join(args.out, "frames", case["id"], "summary")
        got, source, live = PEV.download_task_frames(case["maas_task"], args.maas_ak, outdir, n=args.summary_frames)
        if got:
            bundle = live or bundle
            times = {x.get("frame_index"): x.get("timestamp_ms") for x in (bundle.get("visual") or [])}
            records = [(idx, float(times.get(idx) or 0) / 1000.0, p) for idx, p in got]
    if not records and cached:
        records = [(i, float(times.get(i) or 0) / 1000.0, p) for i, p in enumerate(cached)]
        source = "cached_no_platform"
    if not records:
        return [], "no_frames", bundle, {}
    if args.frame_select == "even":
        picked_idx = R.evenly_pick(list(range(len(records))), args.summary_frames)
        picked = [records[i] for i in picked_idx]
        meta = {"strategy": "uniform", "budget": args.summary_frames, "picked_indices": picked_idx}
    else:
        picked_rows, meta = VE.pick_shot_aware_frames(records, args.summary_frames, bundle.get("scenes") or [])
        picked = [(r["frame_index"], r["time_s"], r["path"]) for r in picked_rows]
    return picked, source, bundle, meta


def dedupe_same_time(picked, limit=None):
    """同一时间戳的帧只保留第一帧（平台偶尔返回两个同时间戳帧，引用会重复且难读）。"""
    out=[]; seen=set()
    for item in picked:
        t=round(float(item[1] or 0),2)
        if t in seen: continue
        seen.add(t); out.append(item)
        if limit and len(out)>=limit: break
    return out


def make_record(case, args):
    t0 = time.time()
    cid = case["id"]
    picked, frame_source, bundle, selection_meta = canonical_frames_v11(case, args)
    picked = dedupe_same_time(picked)
    if not picked:
        return {"id": cid, "title": case.get("title", ""), "status": "no_frames",
                "reason": "no platform frames and media extraction failed", "frames": 0,
                "platform_evidence": {"error": bundle.get("error") or bundle.get("stage_error") or ""}}
    if args.catalog and args.maas_ak and bundle and not bundle.get("error"):
        try:
            bundle["catalog"] = CATALOG.enrich_bundle(bundle, args.maas_ak)
        except Exception as e:
            bundle["catalog"] = {"enabled": True, "error": str(e)[:200]}
    crop_dir = os.path.join(args.out, "frames", cid, "subject_crop")
    pack = VE.build_event_pack(bundle, picked, use_yolo=not args.no_yolo, crop_dir=crop_dir)
    pack.setdefault("engineering", {}).setdefault("frame_selection", {})["selection_meta"] = selection_meta
    pack_text = VE.format_event_pack(pack, max_items=args.event_items)
    payload_frames = [(no, t, data_url(path, args.max_side)) for no, t, path in picked]
    extra_images = []
    crop = (pack.get("engineering") or {}).get("subject_crop") or {}
    if crop.get("used") and crop.get("path"):
        try:
            extra_images.append(("主体 %s / frame %s" % (crop.get("track_id"), crop.get("frame_index")),
                                 data_url(crop["path"], args.max_side)))
        except Exception:
            pass
    msgs = P.build_v11_summary_messages(payload_frames, pack_text, bundle.get("platform_summary") or "",
                                        extra_images=extra_images)
    calls = []
    candidates = []
    try:
        ans, r, label = call_summary(msgs, args, label="primary")
        calls.append({"label": label, "tokens": r.get("total_tokens"), "latency_s": r.get("latency_s"),
                      "finish_reason": r.get("finish_reason"), "json_ok": bool(ans.get("slots")),
                      "answer_keys": sorted(ans.keys()), "slot_keys": sorted((ans.get("slots") or {}).keys()),
                      "raw_text_sample": str(r.get("text") or "")[:1200]})
        candidates.append(("primary", ans, r))
        val = VE.validate_v11_text(ans.get("human_summary") or "", pack, min_chars=args.min_chars,
                                   declared_stages=len(ans.get("timeline_narrative") or []))
        if args.repair and not val["ok"]:
            repair_msgs = P.build_v11_repair_messages(ans, pack_text, val["errors"])
            ans2, r2, label2 = call_summary(repair_msgs, args, label="repair")
            calls.append({"label": label2, "tokens": r2.get("total_tokens"), "latency_s": r2.get("latency_s"),
                          "finish_reason": r2.get("finish_reason"), "json_ok": bool(ans2.get("slots")),
                          "answer_keys": sorted(ans2.keys()), "slot_keys": sorted((ans2.get("slots") or {}).keys()),
                          "raw_text_sample": str(r2.get("text") or "")[:1200]})
            candidates.append(("repair", ans2, r2))
    except Exception as e:
        candidates.append(("error", {"slots": {}, "human_summary": "", "error": str(e)[:300]}, {"text": ""}))
    # 确定性兜底也参与比较；只在它确实更满足覆盖/长度/越权约束时才会被选中。
    best_source = ""
    best_ans = None
    best_text = ""
    best_val = None
    for src, ans, r in candidates:
        if not isinstance(ans, dict):
            continue
        text = ans.get("human_summary") or ""
        val = VE.validate_v11_text(text, pack, min_chars=args.min_chars,
                                   declared_stages=len(ans.get("timeline_narrative") or []))
        rank = (val["ok"], val["metrics"].get("coverage", 0), val["metrics"].get("chars", 0), -len(val["errors"]))
        if best_val is None or rank > (best_val["ok"], best_val["metrics"].get("coverage", 0), best_val["metrics"].get("chars", 0), -len(best_val["errors"])):
            best_source, best_ans, best_text, best_val = src, ans, text, val
    if best_ans is None:
        base = candidates[0][1] if candidates else {"slots": {}, "human_summary": ""}
        best_text = VE.compose_fallback_summary(pack, base)
        best_val = VE.validate_v11_text(best_text, pack, min_chars=args.min_chars,
                                       declared_stages=len(base.get("timeline_narrative") or []))
        best_ans = normalize_ans(dict(base, human_summary=best_text))
        best_source = "fallback"
    else:
        fallback = VE.compose_fallback_summary(pack, best_ans)
        fb_val = VE.validate_v11_text(fallback, pack, min_chars=args.min_chars,
                                      declared_stages=len(best_ans.get("timeline_narrative") or []))
        best_rank = (best_val["ok"], best_val["metrics"].get("coverage", 0), best_val["metrics"].get("chars", 0), -len(best_val["errors"]))
        fb_rank = (fb_val["ok"], fb_val["metrics"].get("coverage", 0), fb_val["metrics"].get("chars", 0), -len(fb_val["errors"]))
        best_frame_bad = any(x.startswith("frame_") or x == "invalid_frame_reference_format" for x in (best_val.get("errors") or []))
        fb_frame_bad = any(x.startswith("frame_") or x == "invalid_frame_reference_format" for x in (fb_val.get("errors") or []))
        if fb_rank > best_rank or ((best_frame_bad or not EP.extract_frame_citations(best_text)) and not fb_frame_bad and EP.extract_frame_citations(fallback)):
            best_text, best_val, best_source = fallback, fb_val, "fallback"
    best_ans["human_summary"] = best_text
    # 生成后处理：无帧级依据品牌降级、路名按 OCR 收窄、ASR 补采、句末闭合（规则固化）。
    post_text, post_notes = SP.apply_postprocess(best_ans["human_summary"], pack)
    best_ans["human_summary"] = post_text
    frame_refs = VE.pack_frame_refs(pack)
    slot_errs = EP.validate_summary_packet(best_ans, human=True, frame_refs=frame_refs, require_frame_citations=True)
    # 最终再做一次硬清洗，防止兜底拼接带回否定结论。
    best_ans["human_summary"] = EP.normalize_frame_citations(VE.strip_banned_conclusions(best_ans["human_summary"]))
    best_val = VE.validate_v11_text(best_ans["human_summary"], pack, min_chars=args.min_chars,
                                   declared_stages=len(best_ans.get("timeline_narrative") or []))
    integrity = ((pack.get("engineering") or {}).get("frame_integrity") or {"ok": False})
    maas_summary = str(bundle.get("platform_summary") or "")
    rec = {
        "id": cid,
        "title": case.get("title", ""),
        "status": "ok" if best_ans.get("human_summary") else "error",
        "stage": "summary_only_v11",
        "model": args.model,
        "temperature": 0,
        "thinking": "disabled",
        "prompt_template": P.V11_TEMPLATE_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "slots": best_ans.get("slots") or {},
            "machine_facts": best_ans.get("machine_facts") or [],
            "timeline_narrative": best_ans.get("timeline_narrative") or [],
            "uncertainties": best_ans.get("uncertainties") or [],
            "evidence_gaps": best_ans.get("evidence_gaps") or pack.get("evidence_gaps") or [],
            "human_summary": best_ans.get("human_summary") or "",
            "validation_errors": slot_errs + [x for x in best_val.get("errors") or [] if x not in slot_errs],
            "postprocess": post_notes,
            "validation_v11": best_val,
            "selected_source": best_source,
            "frames": len(payload_frames),
            "frame_source": frame_source,
            "frame_selection": selection_meta,
            "input_integrity": integrity,
            "maas_summary_chars": len(maas_summary),
            "summary_chars": len(best_ans.get("human_summary") or ""),
            "chars_vs_maas": round(len(best_ans.get("human_summary") or "") / max(1, len(maas_summary)), 3),
        },
        "event_pack": {
            "version": pack.get("version"),
            "stats": pack.get("stats") or {},
            "required_terms": pack.get("required_terms") or [],
            "evidence_gaps": pack.get("evidence_gaps") or [],
            "timeline": pack.get("timeline") or [],
            "tracks": pack.get("tracks") or [],
            "brand_candidates": pack.get("brand_candidates") or [],
            "engineering": pack.get("engineering") or {},
            "engineering_facts": pack.get("engineering_facts") or [],
            "catalog": pack.get("catalog") or {},
        },
        "platform_evidence": {
            "task_id": bundle.get("task_id"), "strategy_id": bundle.get("strategy_id"),
            "status": bundle.get("status"), "task_stages": bundle.get("task_stages"),
            "channels": bundle.get("channels"), "media": bundle.get("media"),
            "returned_frame_count": bundle.get("returned_frame_count"),
            "frame_count_reported": bundle.get("frame_count_reported"),
            "frame_hard_limit": bundle.get("frame_hard_limit"),
            "frames_may_be_truncated": bundle.get("frames_may_be_truncated"),
            "brand_mentions": bundle.get("brand_mentions"),
            "visual_count": len(bundle.get("visual") or []), "ocr_count": len(bundle.get("ocr") or []),
            "asr_count": len(bundle.get("asr") or []),
            "platform_summary_chars": len(maas_summary),
            "platform_fact_count": len(bundle.get("platform_facts") or []),
            "event_timeline_count": len(bundle.get("event_timeline") or []),
            "violation_count": len(bundle.get("violations") or []),
            "claims_count": len(bundle.get("claims_without_visual_evidence") or []),
            "image_recognition_count": len((bundle.get("image_recognition") or {}).get("matches") or (bundle.get("image_recognition") or {}).get("items") or []),
            "voiceprint_count": len((bundle.get("voiceprint") or {}).get("items") or []),
        },
        "calls": calls,
        "total_s": round(time.time() - t0, 2),
        "total_tokens": sum(int(x.get("tokens") or 0) for x in calls if isinstance(x, dict)),
        "frame_files": [os.path.basename(x[2]) for x in picked],
        "all_frame_count": len(R.frame_files(case.get("frames_dir") or "")),
    }
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description="v11 高密度视频摘要 smoke")
    ap.add_argument("--out", default=os.path.join(HERE, "results_sum45_v11"))
    ap.add_argument("--model", default="doubao-seed-2-1-lite")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--maas-ak", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--use-platform", dest="use_platform", action="store_true", default=True)
    ap.add_argument("--no-platform", dest="use_platform", action="store_false")
    ap.add_argument("--base-url", default="https://maas.zhiruicx.com/token/v1")
    ap.add_argument("--summary-frames", type=int, default=12)
    ap.add_argument("--max-side", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=5000)
    ap.add_argument("--min-chars", type=int, default=500)
    ap.add_argument("--event-items", type=int, default=36)
    ap.add_argument("--frame-select", choices=["shot", "even"], default="shot")
    ap.add_argument("--catalog", dest="catalog", action="store_true", default=True)
    ap.add_argument("--no-catalog", dest="catalog", action="store_false")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--ids-file", default="")
    ap.add_argument("--no-yolo", dest="no_yolo", action="store_true", default=False)
    ap.add_argument("--no-repair", dest="repair", action="store_false", default=True)
    ap.add_argument("--thinking", action="store_true")
    args = ap.parse_args(argv)
    args.api_key = args.api_key or os.environ.get("ARK_API_KEY", "")
    if not args.api_key:
        print("缺少 ARK_API_KEY（或 --api-key）", file=sys.stderr)
        return 2
    if not args.maas_ak:
        args.maas_ak = os.environ.get("MAAS_API_KEY", "")
    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, "results.jsonl")
    existing = {}
    if os.path.exists(out_path):
        for line in io.open(out_path, encoding="utf-8"):
            try:
                row = json.loads(line)
                if row.get("id"):
                    existing[row["id"]] = row
            except Exception:
                pass
    cases = load_cases()
    wanted = set()
    if args.only:
        wanted.update(x.strip() for x in args.only.split(",") if x.strip())
    if args.ids_file:
        with open(args.ids_file, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            wanted.update(str(x) for x in data)
        elif isinstance(data, dict):
            wanted.update(str(x) for x in (data.get("ids") or []))
    if wanted:
        cases = [c for c in cases if c["id"] in wanted]
    if args.limit:
        cases = cases[:args.limit]
    todo = [c for c in cases if c["id"] not in existing]
    print("v11 summaries: total=%d existing=%d todo=%d workers=%d yolo=%s" % (
        len(cases), len(existing), len(todo), args.workers, not args.no_yolo))
    lock = threading.Lock()
    written = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(make_record, c, args): c for c in todo}
        for fut in as_completed(futs):
            c = futs[fut]
            try:
                row = fut.result()
            except Exception as e:
                row = {"id": c["id"], "title": c.get("title", ""), "status": "error", "reason": str(e)[:400]}
            with lock:
                with io.open(out_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                written.append(row)
                print("%s %s chars=%s ok=%s tokens=%s" % (
                    row.get("id"), row.get("status"),
                    (row.get("summary") or {}).get("summary_chars"),
                    (row.get("summary") or {}).get("validation_v11", {}).get("ok"),
                    row.get("total_tokens", "")), flush=True)
    order = {c["id"]: i for i, c in enumerate(load_cases())}
    merged = dict(existing)
    for row in written:
        merged[row.get("id")] = row
    ordered = sorted(merged.values(), key=lambda x: order.get(x.get("id"), 9999))
    with io.open(out_path, "w", encoding="utf-8") as f:
        for row in ordered:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    ok = [x for x in ordered if x.get("status") == "ok" and (x.get("summary") or {}).get("human_summary")]
    passed = [x for x in ok if (x.get("summary") or {}).get("validation_v11", {}).get("ok")]
    print("done ok=%d / %d, gate_pass=%d -> %s" % (len(ok), len(ordered), len(passed), out_path))
    return 0 if len(ok) >= len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())