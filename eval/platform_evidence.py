# -*- coding: utf-8 -*-
"""按当前 MaaS 底座抽取任务、阶段产物和可追溯的多源证据。"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from modelname_map import brands_of

MAAS_BASE = os.environ.get("MAAS_BASE", "https://maas.zhiruicx.com").rstrip("/")
FRAME_HARD_LIMIT = 200
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def task_id_from_url(task_url):
    text = str(task_url or "").strip().rstrip("/")
    m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", text)
    if m:
        return m.group(1)
    return text.split("/")[-1]


def api_get(path, ak, timeout=40):
    if not ak:
        raise RuntimeError("缺少 MaaS API key")
    url = MAAS_BASE + path
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + ak, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode("utf-8"))
    if int(payload.get("code", -1)) != 0:
        raise RuntimeError("MaaS 返回错误: %s" % str(payload.get("message") or "")[:200])
    return payload.get("data") or {}


def get_task(task_url, ak):
    tid = task_id_from_url(task_url)
    return api_get("/api/v1/tasks/" + urllib.parse.quote(tid), ak)


def get_stages(task_url, ak):
    tid = task_id_from_url(task_url)
    return api_get("/api/v1/tasks/" + urllib.parse.quote(tid) + "/stages", ak)


def get_voiceprint_matches(news_uuid, ak):
    # 接口参数虽然叫 task_id，但存的是 news_uuid；调用方必须传内容 news_uuid。
    return api_get("/api/v1/voiceprint/matches?task_id=" + urllib.parse.quote(str(news_uuid)), ak)


def get_image_recognition(task_id, ak):
    tid = task_id_from_url(task_id)
    # 任务级读接口：任务详情 / stages / image-recognition 鉴权一致。
    return api_get("/api/v1/tasks/" + urllib.parse.quote(tid) + "/image-recognition", ak)


def clean_fact_text(text):
    """去掉平台内部 L1/违规线索标记，只保留可对外的事实句。"""
    s = str(text or "").replace("\r", "\n").strip()
    for marker in ("【细判 L1 候选", "【违规线索】", "【平台内部"):
        if marker in s:
            s = s.split(marker, 1)[0].strip()
    s = re.sub(r"【[^】]{0,100}】", "", s).strip()
    return s


def strip_uncertainty_prefix(text):
    s = str(text or "").strip()
    s = re.sub(r"^(疑似为|疑似|可能是|可能为|可能是为|推测为|推测|大概为|大概|或为|像是)\s*", "", s)
    return s.strip()


def _brand_mention(raw):
    raw = str(raw or "").strip()
    evidence = ""
    m = re.search(r"[（(]([^）)]{2,120})[）)]", raw)
    if m:
        evidence = m.group(1).strip()
    base = re.sub(r"[（(][^）)]*[）)]", "", raw).strip()
    clean = strip_uncertainty_prefix(base)
    return {"raw": raw, "clean": clean, "brands": brands_of(clean), "evidence": evidence}


def _jsonish(v):
    if isinstance(v, dict):
        return v
    if isinstance(v, str) and v.strip():
        try:
            return json.loads(v)
        except Exception:
            return {}
    return {}


def _media(result):
    out = []
    for m in result.get("media") or []:
        if not isinstance(m, dict):
            continue
        out.append({
            "kind": m.get("kind"),
            "url": m.get("url"),
            "content_hash": m.get("content_hash"),
            "duration_ms": m.get("duration_ms"),
            "duration_sec": m.get("duration_sec"),
            "asset_id": m.get("asset_id"),
        })
    return out


def build_evidence_bundle(task_url, ak):
    detail = get_task(task_url, ak)
    result = detail.get("result") or {}
    stage_data = {}
    stage_error = ""
    try:
        stage_data = get_stages(task_url, ak)
    except Exception as e:
        stage_error = str(e)[:200]

    stages = []
    stage_by_name = {}
    for s in stage_data.get("stages") or []:
        if not isinstance(s, dict):
            continue
        name = str(s.get("stage") or "")
        item = {
            "stage": name,
            "status": s.get("status"),
            "attempt": s.get("attempt"),
            "duration_ms": s.get("duration_ms"),
            "error": s.get("error"),
            "result": s.get("result") or {},
            "items": s.get("items") or [],
        }
        stages.append(item)
        stage_by_name[name] = item
    result_stages = result.get("stages") if isinstance(result.get("stages"), dict) else {}
    if not result_stages:
        result_stages = {s["stage"]: s["status"] for s in stages if s.get("stage")}

    frames = []
    frame_src = stage_by_name.get("carvlm", {}).get("items") or result.get("frames") or []
    for f in frame_src:
        if not isinstance(f, dict):
            continue
        try:
            fi = int(f.get("frame_index"))
        except Exception:
            fi = None
        txt = clean_fact_text(f.get("vlm_text") or f.get("ocr_text") or "")
        if txt:
            frames.append({"frame_index": fi, "timestamp_ms": f.get("timestamp_ms"),
                           "text": txt, "url": f.get("url"), "source": "visual"})
    frames.sort(key=lambda x: (x["frame_index"] is None, x["frame_index"] if x["frame_index"] is not None else 9999))

    ocr = []
    ocr_src = stage_by_name.get("carocr", {}).get("items") or []
    for f in ocr_src:
        if not isinstance(f, dict):
            continue
        txt = clean_fact_text(f.get("carocr_text") or "")
        if txt:
            ocr.append({"frame_index": f.get("frame_index"), "timestamp_ms": f.get("timestamp_ms"),
                        "text": txt, "url": f.get("url"), "source": "ocr"})
    # frames[].ocr_text 是 carvlm 副产品，不是 carocr 独立字幕轨道，不能混进 ocr。
    frame_ocr = []
    for f in result.get("frames") or []:
        if not isinstance(f, dict):
            continue
        txt = clean_fact_text(f.get("ocr_text") or "")
        if txt and not re.fullmatch(r"帧\d+（[^）]+）", txt):
            frame_ocr.append({"frame_index": f.get("frame_index"), "timestamp_ms": f.get("timestamp_ms"),
                              "text": txt, "url": f.get("url"), "source": "frame_ocr_carvlm"})

    asr = []
    for seg in result.get("asr_segments") or []:
        if not isinstance(seg, dict):
            continue
        txt = clean_fact_text(seg.get("text") or "")
        if txt:
            asr.append({"start_ms": seg.get("start_ms"), "end_ms": seg.get("end_ms"),
                        "text": txt, "source": "asr"})

    platform_summary = clean_fact_text(result.get("ai_summary") or "")
    analysis = _jsonish(result.get("analysis"))
    claims_without_visual_evidence = [clean_fact_text(x) for x in (analysis.get("claims_without_visual_evidence") or []) if clean_fact_text(x)]
    violations = []
    for v in analysis.get("violations") or []:
        if not isinstance(v, dict):
            continue
        violations.append({
            "type": v.get("type"), "subject": v.get("subject"), "basis": v.get("basis"),
            "evidence": clean_fact_text(v.get("evidence") or ""),
            "frame_index": v.get("frame_index"), "time_ms": v.get("time_ms"),
            "confidence": v.get("confidence"), "source": "platform_violation",
        })
    image_recognition = None
    try:
        if detail.get("image_recognition_enabled") or result.get("unit_type") in ("image", "image_text"):
            raw_ir = get_image_recognition(detail.get("task_id") or task_id_from_url(task_url), ak)
            items_ir = raw_ir.get("results") or raw_ir.get("items") or []
            matches_ir = raw_ir.get("matches") or []
            desc_text = "\n".join(str(x.get("description") or "") for x in items_ir if isinstance(x, dict))
            mhit = re.search(r"命中\s*(\d+)\s*帧", desc_text)
            frame_hit_count = int(mhit.group(1)) if mhit else len(matches_ir)
            image_recognition = {
                "task_level": True,
                "image_recognition_enabled": bool(raw_ir.get("image_recognition_enabled")),
                "items": items_ir,
                "matches": matches_ir,
                "match_count": len(matches_ir),
                "entry_match_count": len(matches_ir),
                "frame_hit_count": frame_hit_count,
                "hit_count": len(items_ir),
            }
    except Exception as e:
        image_recognition = {"error": str(e)[:200]}
    voiceprint = None
    try:
        if result_stages.get("voiceprint") == "done":
            news_uuid = detail.get("news_uuid") or result.get("news_uuid") or ""
            vp_result = _jsonish(result.get("voiceprint"))
            review_items = []
            if news_uuid:
                try:
                    review_items = (get_voiceprint_matches(news_uuid, ak).get("items") or [])
                except Exception as e:
                    review_items = []
            review_by_entry = {str(x.get("entry_id")): x for x in review_items if isinstance(x, dict)}
            vp_items = []
            bgm = vp_result.get("bgm_match") if isinstance(vp_result.get("bgm_match"), dict) else None
            if bgm:
                eid = str(bgm.get("id") or "")
                rv = review_by_entry.get(eid) or {}
                vp_items.append({
                    "kind": "bgm", "entry_id": bgm.get("id"), "entry_name": bgm.get("name"),
                    "score": bgm.get("score"), "needs_review": bgm.get("needs_review"),
                    "below_threshold": bgm.get("below_threshold"),
                    "review_state": rv.get("review_state"), "reviewed_at": rv.get("reviewed_at"),
                    "verdict": rv.get("verdict"),
                })
            for sm in vp_result.get("speaker_matches") or []:
                if not isinstance(sm, dict):
                    continue
                eid = str(sm.get("id") or sm.get("entry_id") or "")
                rv = review_by_entry.get(eid) or {}
                vp_items.append({
                    "kind": "speaker", "entry_id": sm.get("id") or sm.get("entry_id"),
                    "entry_name": sm.get("name") or sm.get("entry_name"), "score": sm.get("score"),
                    "needs_review": sm.get("needs_review"), "below_threshold": sm.get("below_threshold"),
                    "review_state": rv.get("review_state"), "reviewed_at": rv.get("reviewed_at"),
                    "verdict": rv.get("verdict"),
                })
            seen = {str(x.get("entry_id")) for x in vp_items if x.get("entry_id") is not None}
            for x in review_items:
                if not isinstance(x, dict) or str(x.get("entry_id")) in seen:
                    continue
                vp_items.append({
                    "kind": x.get("kind"), "entry_id": x.get("entry_id"), "entry_name": x.get("entry_name"),
                    "score": x.get("score"), "needs_review": None, "below_threshold": None,
                    "review_state": x.get("review_state"), "reviewed_at": x.get("reviewed_at"),
                    "verdict": x.get("verdict"),
                })
            voiceprint = {
                "task_level": True, "query_key": "news_uuid", "query_param": "task_id",
                "news_uuid": news_uuid, "items": vp_items,
                "match_count": sum(1 for x in vp_items if x.get("needs_review") is True),
                "candidate_count": len(vp_items),
                "pending_review_count": sum(1 for x in vp_items if x.get("review_state") == "pending"),
                "note": "needs_review 来自任务结果对象，表示二值确认需人工核；review_state 来自 matches 留痕，表示复核做没做",
            }
    except Exception as e:
        voiceprint = {"error": str(e)[:200]}
    platform_facts = []
    for fact in analysis.get("facts") or []:
        txt = clean_fact_text(fact)
        if txt:
            platform_facts.append({"text": txt, "source": "platform_analysis"})
    scenes = analysis.get("scenes") or []
    event_timeline = analysis.get("event_timeline") or []
    brand_mentions = []
    for b in (analysis.get("entities") or {}).get("brands") or []:
        brand_mentions.append(_brand_mention(b))
    metadata_text = "\n".join(x for x in [result.get("title"), result.get("digest"), result.get("body")] if x)
    for b in brands_of(metadata_text):
        if not any(x["brands"] and b in x["brands"] for x in brand_mentions):
            brand_mentions.append({"raw": b, "clean": b, "brands": [b], "evidence": "title/body"})

    media = _media(result)
    video_media = next((x for x in media if x.get("kind") == "video" and x.get("url")), None)
    returned_frames = len(result.get("frames") or [])
    return {
        "task_id": detail.get("task_id") or task_id_from_url(task_url),
        "strategy_id": detail.get("strategy_id"),
        "status": detail.get("status") or result.get("status"),
        "task_stages": result_stages,
        "stages": stages,
        "stage_error": stage_error,
        "media": media,
        "video_url": (video_media or {}).get("url"),
        "duration_sec": (video_media or {}).get("duration_sec"),
        "content_hash": (video_media or {}).get("content_hash"),
        "metadata": {
            "title": result.get("title"),
            "digest": result.get("digest"),
            "body": result.get("body"),
            "platform_name": result.get("platform_name"),
            "published_at": result.get("published_at"),
            "ip_location": result.get("ip_location"),
            "author": result.get("author"),
            "source": "title_metadata",
        },
        "visual": frames,
        "ocr": ocr,
        "frame_ocr": frame_ocr,
        "asr": asr,
        "platform_summary": platform_summary,
        "platform_facts": platform_facts,
        "scenes": scenes,
        "event_timeline": event_timeline,
        "violations": violations,
        "claims_without_visual_evidence": claims_without_visual_evidence,
        "image_recognition": image_recognition,
        "voiceprint": voiceprint,
        "brand_mentions": brand_mentions,
        "returned_frame_count": returned_frames,
        "returned_frame_indices": [int(f.get("frame_index")) for f in (result.get("frames") or []) if isinstance(f, dict) and f.get("frame_index") is not None],
        "frame_index_zero_is_cover": True,
        "frame_index_semantics": "use returned frames[].frame_index; analyzed tasks 1-based, collection-only tasks 0-based; do not assume a start index",
        "frame_count_reported": result.get("frame_count"),
        "frame_hard_limit": FRAME_HARD_LIMIT,
        "frames_may_be_truncated": returned_frames >= FRAME_HARD_LIMIT,
        "channels": {
            "visual": bool(frames),
            "ocr": bool(ocr),
            "frame_ocr": bool(frame_ocr),
            "asr": bool(asr),
            "platform_summary": bool(platform_summary),
            "platform_analysis": bool(analysis),
            "platform_violations": bool(violations),
            "claims_without_visual_evidence": bool(claims_without_visual_evidence),
            "image_recognition": bool(image_recognition and not image_recognition.get("error") and (image_recognition.get("items") or image_recognition.get("matches"))),
            "voiceprint": bool(voiceprint and not voiceprint.get("error") and voiceprint.get("items")),
            "media_video": bool(video_media),
        },
    }


def format_evidence_block(bundle, max_visual=12, max_ocr=20, max_asr=12):
    lines = []
    meta = bundle.get("metadata") or {}
    lines.append("[title_metadata] " + " | ".join(
        "%s=%s" % (k, str(meta.get(k) or "")[:300])
        for k in ("platform_name", "published_at", "ip_location", "author", "title", "digest", "body")
        if meta.get(k)
    ))
    if bundle.get("platform_summary"):
        lines.append("[platform_summary] " + str(bundle.get("platform_summary"))[:1200])
    for f in (bundle.get("visual") or [])[:max_visual]:
        lines.append("[visual] 帧%s t=%sms: %s" % (f.get("frame_index"), f.get("timestamp_ms"), str(f.get("text") or "")[:360]))
    for o in (bundle.get("ocr") or [])[:max_ocr]:
        lines.append("[carocr] frame=%s t=%sms: %s" % (o.get("frame_index"), o.get("timestamp_ms"), str(o.get("text") or "")[:240]))
    for o in (bundle.get("frame_ocr") or [])[:max_ocr]:
        lines.append("[frame_ocr_carvlm] frame=%s t=%sms: %s" % (o.get("frame_index"), o.get("timestamp_ms"), str(o.get("text") or "")[:240]))
    for a in (bundle.get("asr") or [])[:max_asr]:
        lines.append("[asr] %s-%sms: %s" % (a.get("start_ms"), a.get("end_ms"), str(a.get("text") or "")[:240]))
    for b in (bundle.get("brand_mentions") or [])[:12]:
        lines.append("[platform_brand] %s -> %s (evidence=%s)" % (b.get("raw"), "/".join(b.get("brands") or []) or "unknown", b.get("evidence") or ""))
    for f in (bundle.get("platform_facts") or [])[:10]:
        lines.append("[platform_analysis] " + str(f.get("text") or "")[:300])
    for v in (bundle.get("violations") or [])[:12]:
        lines.append("[platform_violation] subject=%s type=%s frame=%s: %s" % (v.get("subject"), v.get("type"), v.get("frame_index"), str(v.get("evidence") or "")[:260]))
    for c in (bundle.get("claims_without_visual_evidence") or [])[:12]:
        lines.append("[claim_without_visual_evidence] " + str(c)[:300])
    for s in (bundle.get("scenes") or [])[:8]:
        lines.append("[platform_scene] %s-%sms frames=%s %s: %s" % (s.get("start_ms"), s.get("end_ms"), s.get("frame_range"), s.get("title") or "", str(s.get("description") or "")[:300]))
    for ev in (bundle.get("event_timeline") or [])[:20]:
        lines.append("[platform_event] type=%s time=%sms frame=%s: %s" % (ev.get("type"), ev.get("time_ms"), ev.get("frame_index"), str(ev.get("event") or "")[:260]))
    ir = bundle.get("image_recognition")
    if isinstance(ir, dict) and (ir.get("items") or ir.get("matches")):
        lines.append("[image_recognition] frame_hits=%d entry_matches=%d results=%d task_level=%s" % (
            ir.get("frame_hit_count", 0), len(ir.get("matches") or []), len(ir.get("items") or []), ir.get("task_level", False)))
        for mt in (ir.get("matches") or [])[:8]:
            lines.append("[image_match] entry=%s image_index=%s score=%s verdict=%s" % (
                mt.get("entry_name") or mt.get("entry_id"), mt.get("image_index"), mt.get("score"), mt.get("verdict")))
    vp = bundle.get("voiceprint")
    if isinstance(vp, dict) and vp.get("items"):
        for x in vp.get("items")[:12]:
            lines.append("[voiceprint] kind=%s entry=%s score=%s verdict=%s review_state=%s needs_review=%s below_threshold=%s" % (
                x.get("kind"), x.get("entry_name"), x.get("score"), x.get("verdict"), x.get("review_state"), x.get("needs_review"), x.get("below_threshold")))
    return "\n".join(lines)


def download_task_frames(task_url, ak, outdir, n=12):
    """优先下载任务 frames；没有 frames 时从 result.media.video 下载原片重抽帧。"""
    from fetch import _download
    import frames as F
    bundle = build_evidence_bundle(task_url, ak)
    detail = get_task(task_url, ak)
    result = detail.get("result") or {}
    frame_items = []
    for f in sorted((result.get("frames") or []), key=lambda x: int(x.get("frame_index") or 0)):
        if isinstance(f, dict) and f.get("url"):
            frame_items.append(f)
    os.makedirs(outdir, exist_ok=True)
    got = []
    for f in frame_items:
        idx = int(f.get("frame_index") or 0)
        dst = os.path.join(outdir, "m_%03d.jpg" % idx)
        if not (os.path.exists(dst) and os.path.getsize(dst) > 8 * 1024):
            if not _download(f["url"], dst, timeout=40, min_bytes=8 * 1024):
                continue
        got.append((idx, dst))
    if got:
        return got, "task_frames", bundle
    video_url = (bundle.get("video_url") or "").strip()
    if not video_url:
        for m in result.get("media") or []:
            if isinstance(m, dict) and m.get("kind") == "video" and m.get("url"):
                video_url = m["url"]
                break
    if not video_url:
        return [], "no_media", bundle
    video_path = os.path.join(outdir, "source.mp4")
    if not (os.path.exists(video_path) and os.path.getsize(video_path) > 100 * 1024):
        if not _download(video_url, video_path, timeout=120, min_bytes=100 * 1024):
            return [], "download_failed", bundle
    try:
        dur = float(F.probe(video_path).get("duration_s") or 0)
        picked = F.extract_even(video_path, dur, n, os.path.join(outdir, "even"))
        return [(i, p) for i, (_t, p) in enumerate(picked)], "media_video_even", bundle
    except Exception:
        return [], "extract_failed", bundle


def main():
    import argparse
    ap = argparse.ArgumentParser(description="检查 MaaS 任务的多源证据")
    ap.add_argument("task", help="任务 URL 或 task_id")
    ap.add_argument("--api-key", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    bundle = build_evidence_bundle(args.task, args.api_key)
    if args.json:
        print(json.dumps(bundle, ensure_ascii=False, indent=1))
    else:
        print(format_evidence_block(bundle))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
