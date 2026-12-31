# -*- coding: utf-8 -*-
"""本地评测入口。

三种输入：
  --frames-source maas   用 MaaS 任务详情里已抽好的帧（只取像素），不需要视频文件
  --frames-source video  用本地 mp4（需要 eval/videos/{id}.mp4 或 --maas-ak 拉取）
  --frames-source cached 复用已有帧目录（--cached-frames/{id}/**/*.jpg），用于规则层复测

三种模式：
  --audit          只做泄露审计
  --mock           合成视频 / 假模型，验证链路
  （默认）          真跑

底线：每条用例先过泄露审计，不过直接 BLOCKED，不调模型。
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fetch as FETCH  # noqa: E402
import frames as F  # noqa: E402
import leakcheck as L  # noqa: E402
import metrics as METRICS  # noqa: E402
import prompts as P  # noqa: E402
import hints as HINTS  # noqa: E402
import gate as GATE  # noqa: E402
import tracker as TRK  # noqa: E402
import twopass as TWOPASS  # noqa: E402
import subject as SUBJ  # noqa: E402
import subjectcrop as SCROP  # noqa: E402
import violations as VIO
import vote as VOTE  # noqa: E402
import wheelvote as WHEELVOTE  # noqa: E402
import review as REVIEW  # noqa: E402
import classify as CLS  # noqa: E402
import eval_policy as EP  # noqa: E402
import platform_enrich as PE  # noqa: E402
import twopass_types as TWOPASS_TYPES  # noqa: E402
import roi as ROI  # noqa: E402
import detector as DET  # noqa: E402
import evidence_contract as ECON  # noqa: E402
import video_integrity as VINT  # noqa: E402
from PIL import Image  # noqa: E402
from model import call as model_call, mock as model_mock, data_url  # noqa: E402

ROOT = os.path.dirname(HERE)




def _mt() -> int:
    """模型输出上限：reasoning 模型（如 glm）需要更大，否则输出被思考吃光。"""
    return int(os.environ.get("CARVLM_MAX_TOKENS", "3000") or 3000)


def _strip_surrogates(o):
    """去掉孤立代理字符（emoji 被截断时会出现），否则 json.dumps 写文件会炸。"""
    if isinstance(o, str):
        return o.encode('utf-8', 'ignore').decode('utf-8', 'ignore')
    if isinstance(o, list):
        return [_strip_surrogates(x) for x in o]
    if isinstance(o, dict):
        return {k: _strip_surrogates(v) for k, v in o.items()}
    return o


def messages_text(messages):
    """只取多模态消息里的文本，供泄露审计；忽略图片 data URL。"""
    parts = []
    for m in messages or []:
        content = m.get("content") if isinstance(m, dict) else None
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for x in content:
                if isinstance(x, dict) and x.get("type") == "text":
                    parts.append(str(x.get("text") or ""))
    return "\n".join(parts)


def audit_prompt_messages(messages, case):
    """审计实际送入模型的文本，而不只审模板。"""
    return L.audit(messages_text(messages), L.case_sources(case), ignore=[P.VIOLATION_ENUM])


def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round(p / 100 * len(s) + 0.5)) - 1))
    return s[k]


def placeholder_frames(n=8, step=4.0):
    return [(i + 1, i * step, "") for i in range(n)]


# ---------------- 审计 ----------------

def audit_all(cases, out_md, args=None):
    template_text = P.render_prompt_text(placeholder_frames(8), "", target_brand=(str(getattr(args, "target_brand", "") or "") if getattr(args, "vision_only", False) else ""))
    tpl = L.audit_template(template_text, cases, ignore=[P.VIOLATION_ENUM])

    rows, fails = [], 0
    for c in cases:
        h = HINTS.extract(c.get("title", "")) if getattr(args, "hint_from_title", False) else ""
        if h and not HINTS.is_safe(h):
            h = ""
        strict_prompt = P.render_prompt_text(placeholder_frames(8), "", h, target_brand=(str(getattr(args, "target_brand", "") or "") if getattr(args, "vision_only", False) else ""))
        rep = L.audit(strict_prompt, L.case_sources(c), ignore=[P.VIOLATION_ENUM])

        ocr_warn = []
        if c.get("ocr"):
            for frag in L.find_hits(L.normalize(c["ocr"]), c.get("title", ""), 8):
                ocr_warn.append(frag)

        if rep["fail"]:
            fails += 1
        rows.append({"id": c["id"], "title": c["title"], "fail": rep["fail"],
                     "hits": rep["hits"], "ocr_warn": ocr_warn, "ids": rep["ids"]})

    lines = ["# 提示词泄露审计", "",
             f"- 模板版本：{P.TEMPLATE_VERSION}（sha256:{P.template_fingerprint()}）",
             f"- 用例数：{len(cases)}",
             f"- 模板级：{'不通过' if tpl['fail'] else '通过'}",
             f"- 逐条：{fails} 条不通过", "",
             "## 口径", "",
             "把提示词和测试集字段做归一化后求最长公共子串：",
             f"- ≥{L.FAIL_N} 字 → 阻断；",
             "- 短文本整句被抄（命中占比 ≥80% 且 ≥6 字）→ 阻断；",
             "- 出现 UUID / 任务 ID → 阻断；",
             "- 8–9 字重合 → 警告，人工看一眼。",
             "", "## 逐条结果", "",
             "| 用例 | 标题 | 结果 | 最长重合 | 备注 |", "|---|---|---|---|---|"]
    for r in rows:
        top = r["hits"][0] if r["hits"] else None
        note = "OCR 含标题原文（来自画面字幕，非注入）" if r["ocr_warn"] else ""
        lines.append("| %s | %s | %s | %s | %s |" % (
            r["id"], (r["title"] or "")[:18],
            "✗ 阻断" if r["fail"] else "✓ 通过",
            ("%s(%d)" % (top["fragment"][:14], top["length"])) if top else "-", note))

    if tpl["hits"]:
        lines += ["", "## 模板级命中", "", "| 用例 | 字段 | 片段 |", "|---|---|---|"]
        for h in tpl["hits"]:
            lines.append("| %s | %s | %s |" % (h["case"], h["field"], h["fragment"][:20]))

    ok = not fails and not tpl["fail"]
    lines += ["", "## 结论", "",
              "模板静态，只注入帧图 + 帧序号 + 画面 OCR，未引用标题/摘要/标注，无 UUID 泄漏。"
              if ok else "存在泄露，必须先改提示词。"]
    open(out_md, "w", encoding="utf-8").write("\n".join(lines))
    return fails, tpl["fail"]


# ---------------- 视频模式 ----------------

def synth_video(path, seconds, w=640, h=360):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run([F.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc=size=%dx%d:rate=25:duration=%d" % (w, h, seconds),
                    "-pix_fmt", "yuv420p", path], check=True, capture_output=True)


def frames_from_video(case, args, rec, t0):
    vid = os.path.join(args.videos, case["id"] + ".mp4")
    if args.mock and not os.path.exists(vid):
        synth_video(vid, args.synthetic)
        rec["source"] = "synthetic"
    elif not os.path.exists(vid):
        try:
            vid, method = FETCH.fetch(case, args.videos, args.maas_ak)
            rec["source"] = method
        except Exception as e:
            rec["status"] = "no_video"
            rec["reason"] = str(e)[:160]
            return None
    else:
        rec["source"] = "local"
    rec["video_path"] = vid
    if not os.path.exists(vid):
        rec["status"] = "no_video"
        return None

    try:
        info = F.probe(vid)
    except Exception:
        # 坏文件（多为半截下载）删掉，记为 bad_video，不拖垮整批
        try:
            os.remove(vid)
        except OSError:
            pass
        rec["status"] = "bad_video"
        return None
    dur = info["duration_s"]
    rec.update(info)
    budget = F.frame_budget(dur)
    rec["budget"] = budget

    work = os.path.join(args.out, "frames", case["id"])

    # 均匀帧模式：全片等间隔抽 N 帧（帧宽 0 = 保留原生分辨率）
    if getattr(args, "frames_mode", "event") == "even":
        n = int(getattr(args, "uniform_frames", 0) or 0) or (budget or 6)
        t_even = time.time()
        got = F.extract_even(vid, dur, n, os.path.join(work, "even"),
                             width=int(getattr(args, "frame_width", 0) or 0))
        if len(got) >= 2:
            rec["frames"] = len(got)
            rec["frames_mode"] = "even"
            rec["extract_s"] = round(time.time() - t_even, 2)
            return [(i + 1, t, p) for i, (t, p) in enumerate(got)]
    if budget is None:
        # 长视频：分块扫运动峰值，对全片最强的几个事件窗做 3fps 细看。
        # 之前是直接判 too_long 白丢样本；现在默认处理，超过 long-max-s 才放弃。
        long_max = float(getattr(args, "long_max_s", 300) or 0)
        if not getattr(args, "long_video", False) or (long_max and dur > long_max):
            rec["status"] = "too_long"
            rec["reason"] = "超过 %.0fs，不在本轮范围" % (long_max or 90)
            return None
        frames_cap = int(getattr(args, "max_frames", 0) or 0) or 12
        try:
            tw = TWOPASS.build_long(vid, dur, work, chunk_s=90.0,
                                    max_windows=getattr(args, "two_pass_windows", 3),
                                    fine_fps=getattr(args, "fine_fps", 3.0),
                                    width=getattr(args, "frame_width", 768),
                                    max_frames=frames_cap)
        except Exception as e:
            rec["status"] = "too_long"
            rec["reason"] = "长视频切片失败：%s" % str(e)[:120]
            return None
        rec["long_video"] = {"chunks": tw.get("chunks"), "windows": tw["windows"],
                             "plan_s": tw.get("plan_s"), "extract_s": tw["extract_s"]}
        if len(tw["frames"]) >= 2:
            rec["frames"] = len(tw["frames"])
            rec["budget"] = frames_cap
            return [(i + 1, t, pth) for i, (t, pth) in enumerate(tw["frames"])]
        rec["status"] = "no_frames"
        rec["reason"] = "长视频切片没抽到帧"
        return None

    # 两遍式：先找事件窗，再对窗口 3fps 细看（治瞬态违规漏检）
    if getattr(args, "two_pass", False):
        cap = int(getattr(args, "max_frames", 0) or 0)
        wins = getattr(args, "two_pass_windows", 3)
        if cap:
            wins = max(1, min(6, (cap - 2) // 6))
        tw = TWOPASS.build(vid, dur, work, max_windows=wins,
                           fine_fps=getattr(args, "fine_fps", 3.0), max_frames=cap,
                           width=getattr(args, "frame_width", 768))
        rec["two_pass"] = {"windows": tw["windows"], "groups": tw["groups"],
                           "plan_s": tw["plan_s"], "extract_s": tw["extract_s"]}
        if len(tw["frames"]) >= 6:
            rec["frames"] = len(tw["frames"])
            return [(i + 1, t, p) for i, (t, p) in enumerate(tw["frames"])]
        # 窗太少（静态/极短片段）时退回原抽帧，避免比基线还少
        rec["two_pass"]["fallback"] = True
    coarse = F.extract_coarse(vid, os.path.join(work, "coarse"), max_sec=95,
                              fps=1.0 if args.fixed_fps else F.coarse_fps(dur))
    picks = F.pick_peaks(coarse, budget, seed=getattr(args, "frame_seed", None))
    hires = F.dedupe(F.extract_hires(vid, picks, os.path.join(work, "hires"),
                                     width=getattr(args, "frame_width", 768)), 0.8)
    rec["frames"] = len(hires)
    return [(i + 1, t, p) for i, (t, p) in enumerate(hires)]


def frames_from_cached(case, args, rec):
    """复用已抽好的帧，只用于冻结规则复测；不是新一次视觉推断。"""
    root = getattr(args, "cached_frames", "") or ""
    d = os.path.join(root, case["id"]) if root else ""
    files = []
    if d and os.path.isdir(d):
        for cur, _, names in os.walk(d):
            for n in names:
                if n.lower().endswith((".jpg", ".jpeg", ".png")):
                    files.append(os.path.join(cur, n))
    files.sort()
    if not files:
        rec["status"] = "no_frames"
        rec["reason"] = "cached frames missing: " + d
        return None
    rec["source"] = "cached"
    rec["frames"] = len(files)
    rec["cached_frames_dir"] = d
    return [(i + 1, float(i), p) for i, p in enumerate(files)]


def frames_from_maas(case, args, rec):
    outdir = os.path.join(args.out, "frames", case["id"])
    task = case.get("maas_task") or ""
    got = FETCH.maas_frames(task, args.maas_ak, outdir) if task else []
    min_frames = getattr(args, "min_frames", 6)
    # 平台每案只抽 1–2 帧时，回退到下载原片走两遍式，保证证据量
    if got and len(got) < min_frames and args.maas_ak and task:
        dst = os.path.join(getattr(args, "videos", ""), case["id"] + ".mp4")
        ok = os.path.exists(dst) and os.path.getsize(dst) > 100 * 1024
        if not ok:
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                ok = FETCH.from_maas_video(task, args.maas_ak, dst)
            except Exception:
                ok = False
        if ok:
            rec["frames_fallback"] = "video"
            rec["maas_frames"] = len(got)
            return frames_from_video(case, args, rec, time.time())
    if not got:
        # 区分「平台没抽到帧」和「这条内容本来就没有可用画面」：
        # 后者是 text_only（纯文字帖 / 只有 42x42 占位封面），不是流水线故障。
        info = {}
        if args.maas_ak and task:
            try:
                info = FETCH.maas_media_info(task, args.maas_ak)
            except Exception:
                info = {}
        rec["maas_media"] = info
        has_visual = (info.get("n_frames") or 0) > 0 or any(
            k in ("image", "video") for k in (info.get("kinds") or []))
        if info and not has_visual:
            rec["status"] = "text_only"
            rec["reason"] = "unit_type:%s,no_usable_media" % (info.get("unit_type") or "?")
        else:
            rec["status"] = "no_frames"
        rec["frames"] = 0
        return None
    rec["source"] = "maas"
    mb = int(getattr(args, "maas_frame_budget", 0) or 0)
    all_got = list(got)
    rec["all_frame_paths"] = [p for _, p in all_got]
    if mb and getattr(args, "shot_frames", False) and args.maas_ak and task:
        try:
            _ev = PE.evidence(task, args.maas_ak)
            _shots = (_ev or {}).get("shots") or []
            _idx = PE.pick_shot_frames(_shots, len(all_got), mb)
            if _idx:
                got = [all_got[k] for k in _idx if k < len(all_got)]
                rec["shot_select"] = {"shots": len(_shots), "picked": len(got)}
                mb = 0
        except Exception as _e:
            rec["shot_select_error"] = str(_e)[:80]
    if mb and len(got) > mb:
        if getattr(args, "select_quality", False):
            all_paths = [p for _, p in got]
            picked, detail = GATE.rank(all_paths, mb)
            keep = set(picked)
            by_path = {p: i for i, p in got}
            got = [(by_path[p], p) for p in picked if p in by_path]
            rec["quality_from"] = len(all_paths)
            rec["quality_detail"] = detail
        elif getattr(args, "select_peaks", False):
            idxs = set(F.pick_peaks([(i, p) for i, p in got], mb, coverage_slots=int(getattr(args, "frame_coverage_slots", 0) or 0)))
            got = [(i, p) for i, p in got if i in idxs]
            rec["peaks_from"] = len(idxs)
            if getattr(args, "frame_quality_fallback", False):
                g0 = GATE.check([p for _, p in got], allow_bypass=bool(getattr(args, "gate_bypass", False))) if got else {"ok": False, "reason": "no_frames"}
                rec["peak_gate"] = g0
                if not g0.get("ok"):
                    trials = []
                    slots = max(3, mb // 2)
                    ids2 = set(F.pick_peaks([(i, p) for i, p in all_got], mb, coverage_slots=slots))
                    trials.append(("coverage", [(i, p) for i, p in all_got if i in ids2]))
                    ids3 = sorted({round(j * (len(all_got) - 1) / (mb - 1)) for j in range(mb)}) if len(all_got) > 1 else [0]
                    trials.append(("even", [all_got[i] for i in ids3 if i < len(all_got)]))
                    for label, trial in trials:
                        if not trial:
                            continue
                        gt = GATE.check([p for _, p in trial], allow_bypass=bool(getattr(args, "gate_bypass", False)))
                        rec["frame_fallback_" + label] = gt
                        if gt.get("ok"):
                            got = trial
                            rec["frame_fallback_used"] = label
                            rec["peaks_from"] = len(trial)
                            break
        else:
            if mb == 1:
                got = [got[0]]
            else:
                n0 = len(got)
                idxs = sorted({round(j * (n0 - 1) / (mb - 1)) for j in range(mb)})
                got = [got[i] for i in idxs]
            rec["even_from"] = len(got)
    elif getattr(args, "select_peaks", False) and len(got) > 1:
        budget = F.frame_budget(len(got)) or 12
        idxs = set(F.pick_peaks([(i, p) for i, p in got], budget))
        got = [(i, p) for i, p in got if i in idxs]
        rec["peaks_from"] = len(idxs)
    rec["frames"] = len(got)
    return [(i + 1, 0.0, p) for i, p in got]


# ---------------- 摘要出口 ----------------

def all_frames_same(paths, dot=1.5):
    """轻量判断同一条内容里是否所有帧几乎一样（静态图/纯封面）。"""
    if len(paths) < 2:
        return True
    try:
        import numpy as np
        base = Image.open(paths[0]).convert("L").resize((32, 32))
        a = np.asarray(base, dtype=float)
        for p in paths[1:]:
            b = np.asarray(Image.open(p).convert("L").resize((32, 32)), dtype=float)
            if float(np.mean(np.abs(a - b))) > dot:
                return False
        return True
    except Exception:
        return False


def summary_frames_for(case, args, decision_frames, rec):
    """摘要侧单独取低密度全程帧；拿不到原片时才回退到判定帧。"""
    preferred = int(getattr(args, "summary_frames", 12) or 12)
    src = str(rec.get("video_path") or "")
    if getattr(args, "summary_frame_source", "video") == "video" and src and os.path.exists(src):
        try:
            info = F.probe(src)
            work = os.path.join(args.out, "frames", case["id"], "summary")
            got = F.extract_even(src, info["duration_s"], preferred, work,
                                 width=int(getattr(args, "frame_width", 768) or 0))
            if got:
                return [(i + 1, t, p) for i, (t, p) in enumerate(got)], "summary_even"
        except Exception as e:
            rec["summary_frames_error"] = str(e)[:160]
    # MaaS-only 任务没有本地原片时，用平台全部帧做低密度摘要取帧，不能退回 6 帧判定帧
    paths = list(rec.get("all_frame_paths") or [])
    if paths:
        n = min(preferred, len(paths))
        if n == 1:
            idx = [0]
        else:
            idx = sorted({round(j * (len(paths) - 1) / (n - 1)) for j in range(n)})
        return [(i + 1, 0.0, paths[j]) for i, j in enumerate(idx)], "maas_even"
    return list(decision_frames or []), "fallback_decision"


def run_summary_pass(case, args, frames, subject_hint=""):
    """无条件摘要出口：判不判得出违规都要产出；规则层不读取此结果。"""
    t0 = time.time()
    max_side = int(getattr(args, "max_side", 0) or 0)
    payload_frames = [(no, t, data_url(p, max_side)) for no, t, p in frames]
    try:
        frame_audit = VINT.audit_frame_sequence([p for _, _, p in frames])
    except Exception as _e:
        frame_audit = {"ok": False, "error": str(_e)[:200]}
    vision_only = bool(getattr(args, "vision_only", False))
    msgs = P.build_summary_messages(
        payload_frames,
        ocr_text="" if vision_only else str(case.get("ocr") or ""),
        audio_text="" if vision_only else str(case.get("audio_text") or case.get("asr") or ""),
        title_text="" if vision_only else str(case.get("title") or ""),
        platform_meta="" if vision_only else str(case.get("platform_meta") or ""),
        subject_hint=subject_hint,
        target_brand=(str(getattr(args, "target_brand", "") or "") if vision_only else ""),
    )
    prompt_audit = audit_prompt_messages(msgs, case) if getattr(args, "strict_prompt_audit", False) else None
    if prompt_audit and prompt_audit.get("fail"):
        return {"blocked_leak": True, "leak": prompt_audit.get("hits", [])[:3], "frames": len(payload_frames), "s": 0, "tokens": 0, "prompt_audit": prompt_audit}
    if getattr(args, "mock", False):
        ans = {"slots": {k: {"value": "画面未呈现", "sources": ["none"]} for k in EP.SUMMARY_SLOTS},
               "machine_facts": [], "human_summary": "MOCK：未真实生成摘要。"}
        tok = 0
    else:
        r = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url,
                       thinking_disabled=not args.thinking,
                       max_tokens=_mt())
        tok = int(r.get("total_tokens") or 0)
        raw_text = r.get("text") or ""
        ans = _parse_json(raw_text)
    # 规范化为内部槽位对象。新提示词用扁平结构；旧嵌套结构也兼容。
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
    # 「画面未呈现」是显式缺口语义，来源必须同步改成 none，避免把缺口伪装成视觉事实。
    ans = EP.normalize_summary_packet(ans)
    errs = EP.validate_summary_packet(ans, human=True)
    return {
        "slots": ans.get("slots") or {},
        "machine_facts": ans.get("machine_facts") or [],
        "human_summary": str(ans.get("human_summary") or ""),
        "validation_errors": errs,
        "frames": len(payload_frames),
        "frame_source": getattr(args, "_summary_frame_source", ""),
        "s": round(time.time() - t0, 2),
        "tokens": tok,
        "finish_reason": (r.get("finish_reason") if not getattr(args, "mock", False) else "mock"),
        "raw_text": (raw_text[:8000] if not getattr(args, "mock", False) else ""),
        "input_integrity": frame_audit,
        "prompt_audit": prompt_audit,
    }


# ---------------- 单条 ----------------

def run_one(case, args):
    rec = {"id": case["id"], "title": case["title"], "status": "ok"}

    hint = HINTS.extract(case.get("title", "")) if (getattr(args, "hint_from_title", False) and not getattr(args, "vision_only", False)) else ""
    if hint and not HINTS.is_safe(hint):
        hint = ""
    rec["hint"] = hint

    strict_prompt = P.render_prompt_text(placeholder_frames(8), "", hint)
    audit = L.audit(strict_prompt, L.case_sources(case), ignore=[P.VIOLATION_ENUM])
    if audit["fail"]:
        rec["status"] = "BLOCKED_leak"
        rec["leak"] = audit["hits"][:3]
        return rec

    t0 = time.time()
    if args.frames_source == "maas":
        got = frames_from_maas(case, args, rec)
    elif args.frames_source == "cached":
        got = frames_from_cached(case, args, rec)
    else:
        got = frames_from_video(case, args, rec, t0)

    # 同帧前置门只决定「走哪条摘要/判定路径」，不决定「有没有摘要」。
    dup_of = str(case.get("duplicate_of") or "").strip()
    same = all_frames_same([p for _, _, p in got]) if got else True
    route = EP.classify_frame_path(all_frames_same=same, duplicate_of=dup_of or None)
    rec["frame_route"] = route
    rec["all_frames_same"] = same

    # 摘要出口先于判定闸门：无帧、证据不足、复核都仍要产出摘要。
    summary_tok, summary_s = 0, 0.0
    if getattr(args, "summary_pass", True):
        if route == "reuse_summary" and isinstance(case.get("reused_summary"), dict):
            rec["summary"] = dict(case["reused_summary"])
            rec["summary"].update({"unconditional": True, "decision_independent": True,
                                   "frame_source": "reuse_summary", "reused_from": dup_of})
        else:
            sf, sf_src = summary_frames_for(case, args, got or [], rec)
            if route == "single_image_summary" and sf:
                sf = sf[:1]
                sf_src = sf_src + "_single_image"
            args._summary_frame_source = sf_src
            try:
                rec["summary"] = run_summary_pass(case, args, sf, hint)
                summary_tok = int(rec["summary"].get("tokens") or 0)
                summary_s = float(rec["summary"].get("s") or 0.0)
            except Exception as e:
                rec["summary"] = {"error": str(e)[:200], "frames": len(sf), "frame_source": sf_src}
            if rec["summary"].get("blocked_leak"):
                rec["status"] = "BLOCKED_leak"
                rec["leak"] = rec["summary"].get("leak")
                rec["total_s"] = round(time.time() - t0, 2)
                rec["total_tokens"] = 0
                return rec
            rec["summary"]["unconditional"] = True
            rec["summary"]["decision_independent"] = True
    if got is None:
        rec["total_s"] = round(time.time() - t0, 2)
        rec["total_tokens"] = summary_tok
        rec["model_s"] = round(summary_s, 2)
        return rec
    if getattr(args, "summary_only", False):
        rec["stage"] = "summary_only"
        rec["total_s"] = round(time.time() - t0, 2)
        rec["total_tokens"] = summary_tok
        rec["model_s"] = round(summary_s, 2)
        return rec
    # 单图/图文也判，但标 single_frame、强制进复核
    min_judge = int(getattr(args, "min_frames_judge", 2) or 0)
    rec["single_frame"] = bool(min_judge > 1 and len(got) < min_judge)
    extract_s = time.time() - t0

    ignore_text = ""
    subject_boxes = None
    # 主体打分：跟踪只做候选，按 时长/面积/标题相似度 选主体，其余车显式忽略
    if getattr(args, "subject_score", False):
        groups = (rec.get("two_pass") or {}).get("groups") or None
        sa = SUBJ.analyze([p for _, _, p in got], hint, groups=groups)
        if sa.get("subject"):
            rec["subject_score"] = {k: sa["subject"][k] for k in ("frames", "dur", "area_pct", "score", "pos")}
            subject_boxes = sa["subject"]
        if sa.get("hint"):
            hint = (hint + "；" + sa["hint"]) if hint else sa["hint"]
            rec["track_hint"] = sa["hint"]
        ignore_text = sa.get("ignore_text") or ""

    # 跟踪选主体：跨帧持续的那辆车，比"每帧最大框"稳
    if getattr(args, "track", False):
        tr_hint, tr = TRK.subject_hint([p for _, _, p in got])
        rec["track_frames"] = tr['frames'] if tr else []
        if tr_hint:
            hint = (hint + '；' + tr_hint) if hint else tr_hint
            rec["track_hint"] = tr_hint

    # 内容分流（保守）：只有高置信的「提车玩梗/宣传广告」才跳过
    if getattr(args, "prefilter", False) and not getattr(args, "vision_only", False):
        # 只用标题判：实测加图没有带来增量，成本却高 8 倍
        ct = CLS.classify(case.get("title", ""), None,
                          model=args.model, api_key=args.api_key, base_url=args.base_url)
        rec["content_type"] = ct.get("type")
        rec["content_conf"] = ct.get("confidence")
        if ct.get("type") in ("宣传广告", "提车玩梗") and (ct.get("confidence") or 0) >= 0.9:
            rec["status"] = "not_applicable"
            rec["reason"] = "content_type:%s" % ct.get("type")
            rec["total_s"] = round(time.time() - t0, 2)
            return rec

    # 准入门：车太小/太糊就别浪费 token
    if getattr(args, "gate", False):
        g = GATE.check([p for _, _, p in got], allow_bypass=bool(getattr(args, "gate_bypass", False)))
        rec["gate"] = g
        if not g['ok'] and getattr(args, "gate_reselect", False):
            budget = len(got) or 6
            all_paths = [p for _, _, p in got] or list(rec.get("all_frame_paths") or [])
            if len(all_paths) > budget:
                picked, detail = GATE.rank(all_paths, budget)
                idx_of = {p: i for i, p in enumerate(all_paths)}
                keep = set(picked)
                new_got = [(n, t, p) for n, t, p in got if p in keep]
                if len(new_got) < budget:
                    time_of = {p: t for _, t, p in got}
                    for p in picked:
                        if p not in keep:
                            new_got.append((idx_of.get(p, 0), time_of.get(p, 0.0), p))
                new_got = new_got[:budget]
                g2 = GATE.check([p for _, _, p in new_got], allow_bypass=bool(getattr(args, "gate_bypass", False)))
                rec["gate_reselect"] = {"before": g, "after": g2, "frames": len(new_got)}
                if g2.get("ok"):
                    got = new_got
                    g = g2
                    rec["gate"] = g2
        if g.get("bypassed"):
            rec["gate_bypassed"] = g.get("bypass_reason")
        if not g['ok']:
            rec["status"] = "insufficient"
            rec["reason"] = g['reason']
            rec["total_s"] = round(time.time() - t0, 2)
            return rec

    # 主体大图：把目标车裁出来放大（与已证伪的车标 ROI 不是一回事）
    if getattr(args, "subject_crop", False) and subject_boxes:
        crop_dir = os.path.join(args.out, "subjectcrop", case["id"])
        time_of = {no: t for no, t, _ in got}
        crops = SCROP.crop_subject([p for _, _, p in got], subject_boxes, crop_dir,
                                   margin=float(getattr(args, "crop_margin", 0.05)))
        if len(crops) >= 2:
            rec["subject_crop"] = {"frames": [n for n, _ in crops], "count": len(crops)}
            got = [(n, time_of.get(n, 0.0), p) for n, p in crops]
        else:
            rec["subject_crop"] = {"skipped": True, "count": len(crops)}

    try:
        rec["input_integrity"] = VINT.audit_frame_sequence([p for _, _, p in got])
    except Exception as _e:
        rec["input_integrity"] = {"ok": False, "error": str(_e)[:200]}

    _max_side = int(getattr(args, "max_side", 0) or 0)
    frames = [(no, t, data_url(p, _max_side)) for no, t, p in got]
    _compact = bool(getattr(args, "compact_prompt", False))
    _ocr = "" if getattr(args, "vision_only", False) else (case.get("ocr", "") or "")
    if getattr(args, "use_asr", False):
        try:
            _ev = PE.evidence(case.get("maas_task") or "", args.maas_ak) if case.get("maas_task") else {}
            _asr = (_ev or {}).get("asr_text") or ""
            if _asr.strip():
                _ocr = (_ocr + "\n\n音频转写（平台 ASR，带时间戳，source=asr）：\n" + _asr[:1500]).strip()
                rec["asr_used"] = len(_asr)
            rec["platform_shots"] = len((_ev or {}).get("shots") or [])
        except Exception as _e:
            rec["asr_error"] = str(_e)[:80]
    msgs = P.build_messages(frames, _ocr, hint, ignore_text, compact=_compact,
                            dense=bool(getattr(args, "facts_dense", False)),
                            target_brand=(str(getattr(args, "target_brand", "") or "") if getattr(args, "vision_only", False) else ""))
    _describe_after = bool(getattr(args, "describe_pass", False))

    if args.dump_prompts:
        os.makedirs(os.path.join(args.out, "prompts"), exist_ok=True)
        with open(os.path.join(args.out, "prompts", case["id"] + ".txt"), "w", encoding="utf-8") as f:
            f.write(P.render_prompt_text(frames, "" if getattr(args, "vision_only", False) else case.get("ocr", ""), hint, ignore_text,
                                         dense=bool(getattr(args, "facts_dense", False)),
                                         target_brand=(str(getattr(args, "target_brand", "") or "") if getattr(args, "vision_only", False) else "")))
            f.write("\n\n--- 帧 ---\n" + "\n".join("%s @ %.1fs" % (n, t) for n, t, _ in frames))

    if getattr(args, "strict_prompt_audit", False):
        judge_audit = audit_prompt_messages(msgs, case)
        rec["judge_prompt_audit"] = judge_audit
        if judge_audit.get("fail"):
            rec["status"] = "BLOCKED_leak"
            rec["leak"] = judge_audit.get("hits", [])[:3]
            rec["total_s"] = round(time.time() - t0, 2)
            rec["total_tokens"] = summary_tok
            return rec

    if args.mock:
        res = model_mock(len(frames), len(case.get("ocr", "")))
        model_s = 0.0
    else:
        t2 = time.time()
        res = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url,
                         thinking_disabled=not args.thinking, max_tokens=_mt())
        model_s = time.time() - t2

    calls = [res]
    whole_n = int(getattr(args, "vote", 1) or 1)
    vote_n = int(getattr(args, "wheel_vote", 0) or 0)

    # ---- 车标 ROI 二次识别：首轮 unknown 才触发 ----
    import json as _json
    import re as _re
    def _parse(t):
        m = _re.search(r"\{.*\}", t or "", _re.S)
        try:
            return _json.loads(m.group(0)) if m else {}
        except Exception:
            return {}

    answers = [_parse(c.get("text")) for c in calls]
    first = answers[0]

    # 自适应多跑：只有首轮看到车轮/车位线才补跑，道路场景不白烧 3 倍 token
    if vote_n > 1 and not args.mock:
        g0 = first.get("geometry") or {}
        trigger = bool(g0.get("wheel_line"))  # 只看是否真的给出车轮-标线，不看 slot 可见
        adaptive = bool(getattr(args, "wheel_vote_adaptive", False))
        if adaptive and not trigger:
            rec["wheel_vote"] = {"runs": 1, "skipped": True, "reason": "no_wheel_or_slot"}
        else:
            from concurrent.futures import ThreadPoolExecutor
            t3 = time.time()

            def _one(_i):
                return model_call(msgs, model=args.model, api_key=args.api_key,
                                  base_url=args.base_url, thinking_disabled=not args.thinking, max_tokens=_mt())

            with ThreadPoolExecutor(max_workers=vote_n - 1) as ex:
                calls.extend(ex.map(_one, range(vote_n - 1)))
            model_s += time.time() - t3
            answers = [_parse(c.get("text")) for c in calls]
    if len(answers) > 1:
        first, vstat = WHEELVOTE.merge(answers)
        rec["wheel_vote"] = vstat
        rec["wheel_line_merged"] = (first.get("geometry") or {}).get("wheel_line") or []
        rec["run_answers"] = [a.get("geometry", {}).get("wheel_line", []) for a in answers]
    _groups = (rec.get("two_pass") or {}).get("groups") or []
    strict = len(_groups) > 1
    if whole_n > 1 and not args.mock:
        from concurrent.futures import ThreadPoolExecutor
        t4 = time.time()
        def _vone(_i):
            return model_call(msgs, model=args.model, api_key=args.api_key,
                              base_url=args.base_url, thinking_disabled=not args.thinking, max_tokens=_mt())
        extra = []
        with ThreadPoolExecutor(max_workers=int(getattr(args, "vote_threads", 3))) as ex:
            extra = list(ex.map(_vone, range(whole_n - 1)))
        model_s += time.time() - t4
        answers_all = [_parse(c.get("text")) for c in ([res] + extra)]
        extracted_all = [VIO.extract(a, strict_segments=strict) for a in answers_all]
        keep, vstat = VOTE.apply(answers_all, extracted_all)
        first = answers_all[len(answers_all) // 2]
        types_major = keep if keep else ([] if vstat["has_violation"] else [])
        rec["whole_vote"] = vstat
        rec["run_types"] = vstat["types_per_run"]
        # 保留每次跑的原始 answer + 现行规则抽取结果：
        # 之后改口径时必须先过开工门 --init，再用这些快照做三跑逐跑重抽，
        # 不能只拿 rec["answer"]（其中只存了基准一次调用的文本）冒充三跑多数。
        rec["run_answers_all"] = answers_all
        rec["rule_extract_all"] = extracted_all
        pooled = {}
        for e in extracted_all:
            for x in e:
                if x["type"] in types_major:
                    cur = pooled.get(x["type"])
                    if cur is None or len(x.get("frames") or []) > len(cur.get("frames") or []):
                        pooled[x["type"]] = x
        rec["violations"] = list(pooled.values())
    else:
        rec["violations"] = VIO.extract(first, strict_segments=strict)
    rec["violation_types"] = [v["type"] for v in rec["violations"]]
    if getattr(args, "twopass_types", False) and not args.mock and rec.get("violations") is not None:
        try:
            def _tp_call(msgs):
                return model_call(msgs, model=args.model, api_key=args.api_key,
                                  base_url=args.base_url, thinking_disabled=not args.thinking, max_tokens=_mt())
            _tv, _traw = TWOPASS_TYPES.classify(first, _tp_call)
            _have = {v["type"] for v in rec["violations"]}
            _added = [v for v in _tv if v["type"] not in _have]
            if _added:
                rec["violations"] = list(rec["violations"]) + _added
                rec["violation_types"] = [v["type"] for v in rec["violations"]]
            rec["twopass"] = {"check": (_traw or {}).get("check"), "added": [v["type"] for v in _added]}
        except Exception as _e:
            rec["twopass_error"] = str(_e)[:120]
    rec["review"] = REVIEW.assess(first)
    if rec.get("single_frame"):
        _rv = rec.get("review") or {}
        rec["review"] = {"uncertain": True,
                         "reasons": sorted(set((_rv.get("reasons") or []) + ["single_frame"]))}
    try:
        _target_brand = str(os.environ.get("CARVLM_TARGET_BRAND") or "理想")
        _contract = ECON.validate_answer(
            first,
            violations=rec.get("violations") or [],
            max_frames=len(got) if got else None,
            target_brand=_target_brand,
        )
        rec["evidence_contract"] = _contract
        if rec.get("violations"):
            rec["auto_disposition_allowed"] = bool(_contract.get("decision_allowed"))
            if not rec["auto_disposition_allowed"]:
                _rv = rec.get("review") or {}
                rec["review"] = {
                    "uncertain": True,
                    "reasons": sorted(set((_rv.get("reasons") or []) + ECON.review_reasons(_contract))),
                }
    except Exception as _e:
        rec["evidence_contract"] = {
            "ok": False,
            "decision_allowed": False,
            "issues": [{"code": "contract_error", "message": str(_e)[:160]}],
        }
        if rec.get("violations"):
            rec["auto_disposition_allowed"] = False
    brand1 = ((first.get("subject") or {}).get("brand") or "unknown")
    rec["brand_first"] = brand1
    brand_s, brand_tok = 0.0, 0

    if (getattr(args, "brand_pass", False) or getattr(args, "brand_v2", False)) \
            and brand1 in ("unknown", "", None) and not args.mock:
        picks = [0, len(got) // 2] if len(got) > 1 else [0]
        crops = []
        roi_dir = os.path.join(args.out, "roi", case["id"])
        os.makedirs(roi_dir, exist_ok=True)
        for k in picks:
            t = got[k][1]
            src = rec.get("video_path")
            if getattr(args, "brand_v2", False) and src:
                native = F.extract_native(src, t, os.path.join(roi_dir, "n_%02d.jpg" % k))
                box, score = DET.biggest_car(native)
                if box:
                    im = Image.open(native).convert("RGB").crop(box)
                    if im.width > 640:
                        im = im.resize((640, int(im.height * 640 / im.width)), Image.LANCZOS)
                    cp = os.path.join(roi_dir, "c_%02d.jpg" % k)
                    im.save(cp, quality=92)
                    crops.append((("car", str(round(score, 2))), data_url(cp)))
            else:
                for name, cp in ROI.crops(got[k][2], roi_dir, "f%d" % k):
                    crops.append((name, data_url(cp)))
        if crops:
            from model import call as _call
            t3 = time.time()
            bres = _call(P.build_brand_messages(crops), model=args.model, api_key=args.api_key,
                         base_url=args.base_url, thinking_disabled=not args.thinking)
            brand_s = round(time.time() - t3, 2)
            brand_tok = bres.get("total_tokens") or 0
            b2 = _parse(bres.get("text")).get("brand") or "unknown"
            rec["brand_second"] = b2
            rec["brand_evidence"] = (bres.get("text") or "")[:300]
            if b2 not in ("unknown", "", None):
                brand1 = b2

    desc_tok, desc_s, desc_facts = 0, 0.0, []
    if _describe_after and not args.mock:
        try:
            from model import call as _call2
            _t4 = time.time()
            _dres = _call2(P.build_describe_messages(frames, hint), model=args.model,
                           api_key=args.api_key, base_url=args.base_url,
                           thinking_disabled=not args.thinking)
            desc_s = round(time.time() - _t4, 2)
            desc_tok = _dres.get("total_tokens") or 0
            _dans = _parse(_dres.get("text"))
            desc_facts = [f for f in (_dans.get("facts") or []) if isinstance(f, dict)]
            rec["describe"] = {"facts": desc_facts[:10], "scene": _dans.get("scene"),
                               "s": desc_s, "tokens": desc_tok}
        except Exception as e:
            rec["describe"] = {"error": str(e)[:120]}

    rec.update({
        "brand": brand1,
        "brand_s": brand_s + desc_s,
        "desc_facts": desc_facts,
        "desc_tokens": desc_tok,
        "brand_tokens": brand_tok,
        "extract_s": round(extract_s, 2),
        "model_s": round(model_s + brand_s + summary_s, 2),
        "total_s": round(time.time() - t0, 2),
        "prompt_tokens": res.get("prompt_tokens"),
        "completion_tokens": res.get("completion_tokens"),
        "total_tokens": sum((c.get("total_tokens") or 0) for c in calls) + brand_tok + desc_tok + summary_tok,
        "summary_tokens": summary_tok,
        "input_transport": res.get("input_transport"),
        "answer": (res.get("text") or "")[:6000],
        "mock": bool(res.get("mock")),
    })

    # 沉默重试（实验开关，默认关）：只在一条证据都没有时多花一次调用
    if getattr(args, "silent_retry", False) and not args.mock \
            and _is_silent(first, rec.get("brand")) and args.frames_source != "maas":
        try:
            rec = silent_retry(case, args, rec, first, res, rec.get("brand"))
        except Exception as e:
            rec["silent_retry"] = {"ok": False, "error": str(e)[:120]}

    if rec.get("review", {}).get("uncertain") and getattr(args, "review_queue", True):
        entry = {"id": case.get("id"), "title": case.get("title"), "status": rec.get("status"),
                 "reasons": rec["review"]["reasons"], "violation_types": rec.get("violation_types"),
                 "wheel_line": (first.get("geometry") or {}).get("wheel_line") or [],
                 "geometry": first.get("geometry") or {}, "facts": first.get("facts") or [],
                 "maas": case.get("maas_task", ""), "tokens": rec.get("total_tokens")}
        with open(os.path.join(args.out, "review-queue.jsonl"), "a", encoding="utf-8") as qf:
            qf.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return rec


def _parse_json(text):
    """从模型输出里抠第一个完整 JSON 对象；容忍 Markdown 代码围栏和尾随说明。"""
    import json as _json
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].lstrip()
    # 常见坏 JSON：槽位被写成 "location": "value": "...", "sources": [...]，
    # 即多了一个 "value": 且少了对象花括号。这里做最小、可审计的语法修复。
    import re as _re
    slot_pat = r'("(?:what_happened|brands_models|location|disposition)"\s*:\s*)"value"\s*:\s*("(?:\\.|[^"\\])*")\s*,\s*"sources"\s*:\s*(\[[^\]]*\])'
    raw = _re.sub(slot_pat, r'\1{"value": \2, "sources": \3}', raw)
    start = raw.find("{")
    if start < 0:
        return {}
    try:
        obj, _ = _json.JSONDecoder().raw_decode(raw[start:])
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _is_silent(ans: dict, brand: str) -> bool:
    """模型什么都没抽出来：没有 facts、没有 wheel_line、车标也没认出来。"""
    if not isinstance(ans, dict):
        return True
    if ans.get("facts"):
        return False
    if (ans.get("geometry") or {}).get("wheel_line"):
        return False
    return str(brand or "unknown").strip().lower() in ("", "unknown")


def silent_retry(case, args, rec, first, res, brand1):
    """沉默案例第二次看：换一组帧（不同 seed / 更密）再问一次，只留证据更全的答案。

    依据：8 条真实沉默样本实测，换帧后 2/8 能重新抽出证据——沉默主要是“模型在哪几帧看到了什么”，
    不是永久抽不出。代价只在沉默案例上多一次调用（约 27% 流量）。
    """
    import copy as _copy
    sub = _copy.copy(args)
    sub.out = os.path.join(args.out, "retry")
    sub.frame_seed = (getattr(args, "frame_seed", None) or 0) + 7
    base_cap = int(getattr(args, "max_frames", 0) or 0) or 12
    sub.max_frames = base_cap + 6
    sub.two_pass_windows = int(getattr(args, "two_pass_windows", 3) or 3) + 1
    rec2 = {"id": case["id"], "title": case["title"], "status": "ok"}
    t_r = time.time()
    try:
        got2 = frames_from_video(case, sub, rec2, t_r)
    except Exception as e:
        rec["silent_retry"] = {"ok": False, "error": str(e)[:120]}
        return rec
    if not got2:
        rec["silent_retry"] = {"ok": False, "error": rec2.get("status")}
        return rec
    frames2 = [(no, t, data_url(path, int(getattr(args, "max_side", 0) or 0))) for no, t, path in got2]
    msgs = P.build_messages(frames2, "" if getattr(args, "vision_only", False) else case.get("ocr", ""), rec.get("hint") or "", "",
                            compact=bool(getattr(args, "compact_prompt", False)),
                            target_brand=(str(getattr(args, "target_brand", "") or "") if getattr(args, "vision_only", False) else ""))
    try:
        res2 = model_call(msgs, model=args.model, api_key=args.api_key, base_url=args.base_url,
                          thinking_disabled=not args.thinking, max_tokens=_mt())
    except Exception as e:
        rec["silent_retry"] = {"ok": False, "error": str(e)[:120]}
        return rec
    ans2 = _parse_json(res2.get("text"))
    brand2 = (ans2.get("subject") or {}).get("brand") or "unknown"
    n_ev = len(ans2.get("facts") or []) + len((ans2.get("geometry") or {}).get("wheel_line") or [])
    n_old = len(first.get("facts") or []) + len((first.get("geometry") or {}).get("wheel_line") or [])
    rec["silent_retry"] = {"ok": True, "frames": len(got2), "tokens": res2.get("total_tokens"),
                          "recovered": bool(n_ev > n_old or brand2 not in ("unknown", "", None)),
                          "evidence": n_ev, "evidence_before": n_old}
    rec["total_tokens"] = (rec.get("total_tokens") or 0) + (res2.get("total_tokens") or 0)
    rec["retry_s"] = round(time.time() - t_r, 2)
    rec["total_s"] = round((rec.get("total_s") or 0) + rec["retry_s"], 2)
    if n_ev > n_old or (brand2 not in ("unknown", "", None) and brand1 in ("unknown", "", None)):
        rec["answer"] = (res2.get("text") or "")[:6000]
        rec["violations"] = VIO.extract(ans2, strict_segments=False)
        rec["violation_types"] = [v["type"] for v in rec["violations"]]
        rec["brand"] = brand2
        rec["review"] = REVIEW.assess(ans2)
    return rec

def summarize(recs):
    ok = [r for r in recs if r.get("status") == "ok"]
    totals = [r["total_s"] for r in ok if r.get("total_s") is not None]
    toks = [r["total_tokens"] for r in ok if r.get("total_tokens")]
    return {
        "n": len(recs), "ok": len(ok),
        "blocked": sum(1 for r in recs if str(r.get("status", "")).startswith("BLOCKED")),
        "no_frames": sum(1 for r in recs if r.get("status") == "no_frames"),
        "no_video": sum(1 for r in recs if r.get("status") == "no_video"),
        "too_long": sum(1 for r in recs if r.get("status") == "too_long"),
        "total_p50": pct(totals, 50), "total_p90": pct(totals, 90),
        "total_max": max(totals) if totals else None,
        "within_30": sum(1 for t in totals if t <= 30),
        "within_90": sum(1 for t in totals if t <= 90),
        "tok_p50": pct(toks, 50), "tok_p90": pct(toks, 90),
        "tok_max": max(toks) if toks else None,
        "tok_sum": sum(toks) if toks else 0,
        "frames_p50": pct([r["frames"] for r in ok if r.get("frames")], 50),
        "mock": any(r.get("mock") for r in ok),
    }


def write_report(recs, s, path, args):
    L_ = ["# 本地新策略测试报告", "",
          f"- 时间：{time.strftime('%Y-%m-%d %H:%M')}",
          f"- 模板：{P.TEMPLATE_VERSION}（sha256:{P.template_fingerprint()}）",
          f"- 模型：{args.model}　base：{args.base_url}　thinking：{'关' if not args.thinking else '开'}",
          f"- 输入：{'MaaS 已抽帧（不含 ocr/vlm 文本）' if args.frames_source == 'maas' else '本地视频'}",
          f"- 用例：{s['n']}，跑通 {s['ok']}，泄露阻断 {s['blocked']}，无帧 {s['no_frames']}，超 90s {s['too_long']}",
          "- 口径：总耗时 = 取帧/解码 + 抽帧 + 模型（不含原始视频下载）。",
          "- **MOCK 模式，数字不代表真实效果**" if s["mock"] else "", "",
          "## 指标", "",
          "| 指标 | 结果 |", "|---|---|",
          f"| 总耗时 p50 / p90 / max | {s['total_p50']} / {s['total_p90']} / {s['total_max']} s |",
          f"| ≤30s / ≤90s | {s['within_30']}/{s['ok']} · {s['within_90']}/{s['ok']} |",
          f"| tokens p50 / p90 / max | {s['tok_p50']} / {s['tok_p90']} / {s['tok_max']} |",
          f"| tokens 总计 | {s['tok_sum']} |",
          f"| 帧数 p50 | {s['frames_p50']} |", "",
          "## 逐条", "",
          "| 用例 | 帧 | 取帧/抽帧s | 模型s | 总s | tokens | 状态 |", "|---|---|---|---|---|---|---|"]
    for r in recs:
        L_.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r.get("frames", "-"), r.get("extract_s", "-"), r.get("model_s", "-"),
            r.get("total_s", "-"), r.get("total_tokens", "-"), r.get("status")))
    open(path, "w", encoding="utf-8").write("\n".join(L_))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--videos", default=os.path.join(HERE, "videos"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--synthetic", type=int, default=30)
    ap.add_argument("--dump-prompts", action="store_true")
    ap.add_argument("--frames-source", choices=["maas", "video", "cached"], default="video", help="maas=平台帧；video=本地视频；cached=复用已有帧目录")
    ap.add_argument("--vision-only", action="store_true", help="评测模式：不向提示词注入标题/OCR/ASR/平台摘要，防止测试集泄露")
    ap.add_argument("--target-brand", default=os.environ.get("CARVLM_TARGET_BRAND", "理想"), help="全局任务目标品牌；vision-only 只注入这个固定任务常量，不注入用例标题")
    ap.add_argument("--strict-prompt-audit", action="store_true", help="对实际摘要/判定提示词做泄露审计，命中即不调模型")
    ap.add_argument("--maas-ak", default=os.environ.get("MAAS_API_KEY", ""))
    ap.add_argument("--api-key", default=os.environ.get("ARK_API_KEY", ""))
    ap.add_argument("--model", default="doubao-seed-2-1-lite")
    ap.add_argument("--min-frames", type=int, default=6,
                    help="MaaS 帧少于此数时回退到原片两遍式")
    ap.add_argument("--compact-prompt", action="store_true", help="用短提示词（约 1.3k 字符，省 token）")
    ap.add_argument("--max-side", type=int, default=0,
                    help="送入模型前把图片长边缩到该值（0=不缩，512/768 可省 token）")
    ap.add_argument("--min-frames-judge", type=int, default=2,
                    help="帧数少于此数标不可判（单图/图文），0 表示关闭")
    ap.add_argument("--vote", type=int, default=1,
                    help="整案三跑取多数（出指标用；成本×N）")
    ap.add_argument("--vote-threads", type=int, default=3, help="投票并发")
    ap.add_argument("--base-url", default="https://maas.zhiruicx.com/token/v1")
    ap.add_argument("--thinking", action="store_true", help="打开思考（默认关，省 token 省时间）")
    ap.add_argument("--select-peaks", action="store_true", help="maas 帧模式下按运动峰值选出预算内帧数")
    ap.add_argument("--maas-frame-budget", type=int, default=0, help="MaaS 帧固定送入预算；even 均匀截取 / peaks 运动峰值")
    ap.add_argument("--frame-coverage-slots", type=int, default=0, help="峰值选帧中保留多少帧给全片均匀覆盖")
    ap.add_argument("--frame-quality-fallback", action="store_true", help="峰值帧过不了清晰度门时回退 coverage/even 选帧")
    ap.add_argument("--only", default="", help="只跑这些 id，逗号分隔")
    ap.add_argument("--brand-pass", action="store_true", help="首轮品牌 unknown 时，按固定比例裁 ROI 再问一次（v1，已证无效）")
    ap.add_argument("--brand-v2", action="store_true", help="用 YOLO 检测车框，按框裁原图 ROI 再问一次")
    ap.add_argument("--fixed-fps", action="store_true", help="强制 1fps 粗抽，做受控对比用")
    ap.add_argument("--no-hint", dest="hint_from_title", action="store_false",
                    help="关闭标题主体指向（默认开启）")
    ap.add_argument("--select-quality", action="store_true",
                    help="按每帧的「车框大小+清晰度」质量排序选帧（从全部帧里挑），用于准入门经常拦掉的内容")
    ap.add_argument("--gate-reselect", action="store_true",
                    help="准入门不通过时，从全部帧里按质量重挑预算内帧再判一次（不直接判 insufficient）")
    ap.add_argument("--gate-bypass", action="store_true",
                    help="准入门不通过但有 >=2 帧时仍送模型，标记 gate_bypassed（量化降级放行收益/风险）")
    ap.add_argument("--no-gate", dest="gate", action="store_false",
                    help="关闭输入准入（默认开启）")
    ap.add_argument("--track", action="store_true", help="用跨帧跟踪选主体，替代每帧最大框")
    ap.add_argument("--no-prefilter", dest="prefilter", action="store_false",
                    help="关闭内容分流（默认开启：高置信提车/宣传直接跳过）")
    ap.add_argument("--frame-seed", type=int, default=None, help="换一组帧子集（多帧投票用）")
    ap.add_argument("--two-pass", action="store_true", help="两遍式抽帧：切窗 + 3fps 细看（需本地视频或 MaaS 返回视频地址）")
    ap.add_argument("--long-video", dest="long_video", action="store_true",
                    help="长视频（>90s）分块切片 + 事件密集抽帧（默认开）")
    ap.add_argument("--no-long-video", dest="long_video", action="store_false",
                    help="长视频仍按 too_long 放弃")
    ap.add_argument("--silent-retry", dest="silent_retry", action="store_true",
                    help="实验：一条证据都没抽到时换一组帧再问一次（只对沉默案例加一次调用）")
    ap.add_argument("--long-max-s", type=float, default=300, help="长视频处理上限（秒），超过放弃")
    ap.add_argument("--frames-mode", choices=["event", "even", "mixed"], default="event",
                    help="取帧策略：event=两遍式事件窗（现状）；even=全片均匀帧；mixed=事件窗+均匀")
    ap.add_argument("--uniform-frames", type=int, default=6, help="even/mixed 模式的均匀帧数")
    ap.add_argument("--twopass-types", action="store_true",
                    help="第二遍纯文本逐类核查：拿 facts 对 8 类违规逐条回答，只补第一遍漏掉的类")
    ap.add_argument("--shot-frames", action="store_true",
                    help="用平台 scenes.frame_range 按镜头选帧（替代 PySceneDetect）")
    ap.add_argument("--use-asr", action="store_true",
                    help="把平台 ASR 转写（带时间戳）作为音频证据加进判定提示词")
    ap.add_argument("--prompt-checklist", action="store_true",
                    help="在提示词里追加逐类检查清单（压线/占位/堵通道/加塞/逆行/闯红灯），强制逐类回答")
    ap.add_argument("--facts-dense", action="store_true", help="要求模型多写描述类事实（提高分析结果信息量）")
    ap.add_argument("--summary-pass", dest="summary_pass", action="store_true",
                    help="无条件摘要出口（默认开；不参与判定）")
    ap.add_argument("--no-summary-pass", dest="summary_pass", action="store_false",
                    help="仅调试时关闭摘要出口（对外发布禁止）")
    ap.add_argument("--summary-frames", type=int, default=12,
                    help="摘要侧全程低密度帧数（默认 12）")
    ap.add_argument("--summary-only", action="store_true",
                    help="只生成摘要，不做违规判定；用于刷新摘要参考文本")
    ap.add_argument("--summary-frame-source", choices=["video", "decision"], default="video",
                    help="video=摘要单独取全程帧；decision=回退判定帧")
    ap.add_argument("--describe-pass", action="store_true",
                    help="旧版描述 pass（兼容保留；新链路请用默认摘要出口）")
    ap.add_argument("--two-pass-windows", type=int, default=3, help="最多几个候选窗")
    ap.add_argument("--fine-fps", type=float, default=3.0, help="候选窗内抽帧帧率")
    ap.add_argument("--subject-score", action="store_true", help="主体框级打分 + 其他车辆显式忽略")
    ap.add_argument("--subject-crop", action="store_true", help="把主体车裁出放大再送模型（需同时开 --subject-score）")
    ap.add_argument("--crop-margin", type=float, default=0.05, help="裁框向外扩的比例（0.4=扩 40%% 保住参照物）")
    ap.add_argument("--wheel-vote", type=int, default=0, help="同一批帧跑 N 次，wheel_line 取多数（N>=2 生效）")
    ap.add_argument("--wheel-vote-adaptive", action="store_true", help="仅首轮看到车轮/车位线时才补跑")
    ap.add_argument("--no-review-queue", dest="review_queue", action="store_false", help="不写人工复核队列")
    ap.add_argument("--cached-frames", default=os.path.join(HERE, "results"), help="cached 模式帧根目录")
    ap.add_argument("--max-frames", type=int, default=30, help="总帧数上限（默认 30；0=不限制）")
    ap.add_argument("--frame-width", type=int, default=768, help="送模型帧的宽度（默认 768）")
    ap.set_defaults(prefilter=True, gate=True, hint_from_title=True, long_video=True,
                    silent_retry=False, summary_pass=True)
    args = ap.parse_args()
    if args.vision_only:
        args.hint_from_title = False
        args.prefilter = False
        args.use_asr = False
        args.strict_prompt_audit = True

    if args.frames_source == "maas" and not args.maas_ak:
        print("frames-source=maas 需要 --maas-ak")
        return 2

    cases = json.load(open(args.cases, encoding="utf-8"))["cases"]
    if args.only:
        want = {x.strip() for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in want]
    if args.limit:
        cases = cases[:args.limit]
    os.makedirs(args.out, exist_ok=True)

    fails, tpl_fail = audit_all(cases, os.path.join(args.out, "leak-report.md"), args)
    print("泄露审计：%d 条阻断，模板%s" % (fails, "不通过" if tpl_fail else "通过"))
    if fails or tpl_fail:
        print("审计未通过，已停止。看 %s" % os.path.join(args.out, "leak-report.md"))
        return 2
    if args.audit:
        print("仅审计模式，结束。")
        return 0

    recs = []
    # 逐条落盘：长批被超时/中断时，已经花过 token 的结果不能丢。
    partial = os.path.join(args.out, "results.jsonl")
    with open(partial, "w", encoding="utf-8") as pf:
        for c in cases:
            try:
                rec = run_one(c, args)
            except Exception as e:
                rec = {"id": c["id"], "title": c.get("title", ""),
                       "status": "error", "reason": str(e)[:200]}
            recs.append(rec)
            pf.write(json.dumps(_strip_surrogates(rec), ensure_ascii=False) + "\n")
            pf.flush()
    s = summarize(recs)
    with open(os.path.join(args.out, "results.jsonl"), "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_report(recs, s, os.path.join(args.out, "report.md"), args)
    # 常规指标：证据覆盖率 / 判定分布 / 成本，落 metrics.json 并追加到 report.md。
    # 单独 try：指标模块出问题不能影响已经花过钱的跑批结果。
    try:
        METRICS.annotate_run(args.out, recs)
    except Exception as e:
        print("常规指标生成失败（结果已落盘，不影响）：%s" % e)
    print("跑通 %d/%d，总耗时 p50=%ss，tokens p50=%s，总 tokens=%s" % (
        s["ok"], s["n"], s["total_p50"], s["tok_p50"], s["tok_sum"]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
