# -*- coding: utf-8 -*-
"""「事实→类型」对齐的候选规则（实验用，不直接改线上 violations.py）。

背景：换帧后从沉默案例里抽出的事实多是中性描述，现行规则靠关键词就升级成违规，
在 34 条硬数据上出 2 个误报（b5-41 堵通道、b5-49 压线）。

第一版闸门（占用类必须≥2帧 + 路肩词表）实测：硬数据集 P50→75/R33→50，
但重放集掉了 2 个 TP（all-091 单帧堵通道、all-141 单帧占位）又多 1 个 FP（all-128 路肩旁），
原因是闸门太粗。第二版按「同类文本为什么一个判一个不判」重做：

  1. 堵通道：必须落在「出入口/安全出口/消防/门洞」或「斜停/横停/占用/堵挡」；
     泛泛的「停在通道区域内」不判（b5-41 无违规 vs all-013 安全出口门 → 有违规，靠这个分开）；
  2. 斑马线：「线上」只有停车语境才算压线；有变道/行驶描述时是正常通过，不判（b5-49）；
  3. 路肩/路缘/绿化带：必须是「车轮/车身处于/进入/压上…区域」，
     「紧邻/旁边」不算（b5-48 该判、b5-16 与 all-128 不该判）。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import violations as V  # noqa: E402

# 堵通道的"落点"证据：出入口/安全出口/消防通道，或明确的占用/斜横停描述
PASS_ANCHOR = ("出入口", "安全出口", "消防", "门洞", "大门", "闸口", "道闸",
               "斜停", "斜向停", "横停", "横向停", "骑跨", "占用", "占据",
               "堵住", "堵死", "堵塞", "挡住")
DRIVING = ("变道", "并线", "并入", "驶入", "行驶", "通过", "穿过", "加塞", "向前")
SHOULDER = ("路肩", "路缘", "绿化带", "花坛", "草坪", "隔离带")
SHOULDER_ON = ("处于", "进入", "压上", "压在", "位于", "停上", "开上")
SHOULDER_NEAR = ("紧邻", "旁边", "附近", "旁", "之间", "旁侧")


def _quotes(answer):
    return " ".join(str(f.get("quote") or "") for f in (answer.get("facts") or [])
                    if isinstance(f, dict))


def _crosswalk(v):
    q = str(v.get("quote") or "")
    return ("斑马" in q) or ("人行横道" in q)


def _pass_ok(v) -> bool:
    """堵通道必须命中落点证据，否则只是"停在通道边上"。"""
    q = str(v.get("quote") or "")
    return any(k in q for k in PASS_ANCHOR)


def _shoulder(answer):
    """轮/车身真的压上/进入路肩、绿化带类区域才算占人行道；紧邻/旁边不算。"""
    for f in (answer.get("facts") or []):
        if not isinstance(f, dict):
            continue
        q = str(f.get("quote") or "")
        if not any(k in q for k in SHOULDER):
            continue
        if not any(k in q for k in SHOULDER_ON):
            continue
        if any(k in q for k in SHOULDER_NEAR):
            continue
        if not any(k in q for k in ("车轮", "轮", "车身", "车头", "车尾")):
            continue
        fr = f.get("frames") or []
        if len(fr) < 1:
            continue
        return {"type": "停人行道或黄线区", "frames": [int(x) for x in fr],
                "quote": q[:60], "rule": "shoulder"}
    return None


def extract(answer, gated=True):
    base = V.extract(answer)
    if not gated:
        return base
    out = []
    driving = any(k in _quotes(answer) for k in DRIVING)
    for v in base:
        t = v["type"]
        # 堵通道：没有任何落点证据（出入口/消防/斜横停/占用）时，单帧不判——
        # b5-41 就是「单帧 + 停在通道区域内」；多帧的（all-013/all-203 等）照样保留
        if t == "堵通道" and not _pass_ok(v) and len(v.get("frames") or []) < 2:
            continue
        if t == "压线" and _crosswalk(v) and driving:
            continue
        out.append(v)
    extra = _shoulder(answer)
    if extra and extra["type"] not in {v["type"] for v in out}:
        out.append(extra)
    return out


def types(answer, gated=True):
    return [v["type"] for v in extract(answer, gated)]
