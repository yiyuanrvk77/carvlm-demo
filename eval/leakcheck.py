# -*- coding: utf-8 -*-
"""提示词泄露审计。

目的：防止"自己出题考自己"——测试集的标题、原 AI 摘要、人工标注、期望结论
一旦进了提示词，模型等于拿着答案做题，指标全部作废。

判定口径：
  归一化（NFKC + 去标点空白 + 小写）后，提示词与测试集文本的最长公共子串
  >= FAIL_N 个字符 → 阻断（不跑这条）
  8..FAIL_N-1 → 警告，人工看一眼
  另外单独检查 UUID/任务ID 是否进了提示词
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata

FAIL_N = 10
WARN_N = 8

_PUNCT = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+", re.UNICODE)
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def normalize(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text).lower()
    return _PUNCT.sub("", text)


def is_leak(hit_len: int, source_len: int, fail_n: int = FAIL_N) -> bool:
    """短文本整句被抄进去也算泄露：命中占比 >=80% 且不短于 6 字。"""
    if hit_len >= fail_n:
        return True
    if source_len and hit_len >= 6 and hit_len / source_len >= 0.8:
        return True
    return False


def find_hits(prompt_norm: str, text: str, min_len: int = WARN_N) -> list:
    """返回 text 中出现在 prompt 里的片段（已归一化）。"""
    tn = normalize(text)
    hits = []
    i, L = 0, len(tn)
    while i <= L - min_len:
        if tn[i:i + min_len] in prompt_norm:
            j = i + min_len
            while j < L and tn[i:j + 1] in prompt_norm:
                j += 1
            hits.append(tn[i:j])
            i = j
        else:
            i += 1
    return hits


def audit(prompt: str, sources: dict, fail_n: int = FAIL_N, warn_n: int = WARN_N, ignore=None) -> dict:
    """sources: {来源名: 文本}，来源名会原样出现在报告里。

    ignore: 共享词表（如官方违规枚举）。这些是平台公共词汇，不属于任何一条用例，
    不参与重合判定，否则「违规场景清单」会和用例摘要里的同名词表撞车，产生假阳性。
    """
    pn = normalize(prompt)
    for ig in (ignore or []):
        pn = pn.replace(normalize(ig), "")
    result = {"prompt_chars": len(prompt), "prompt_norm_chars": len(pn),
              "fail": False, "warn": False, "hits": [], "ids": []}

    for name, text in sources.items():
        if not text:
            continue
        source_len = len(normalize(text))
        for frag in find_hits(pn, text, warn_n):
            hit = is_leak(len(frag), source_len, fail_n)
            result["hits"].append({"source": name, "length": len(frag),
                                   "fragment": frag, "leak": hit})
            if hit:
                result["fail"] = True
            else:
                result["warn"] = True

    for m in _UUID.findall(prompt):
        result["ids"].append(m)
        result["fail"] = True

    result["hits"].sort(key=lambda h: -h["length"])
    result["hits"] = result["hits"][:20]
    return result


def audit_template(template: str, cases: list, fail_n: int = FAIL_N, ignore=None) -> dict:
    """模板级检查：模板本身不能命中任何一条测试集文本（含标题/摘要/标注）。"""
    pn = normalize(template)
    for ig in (ignore or []):
        pn = pn.replace(normalize(ig), "")
    bad = []
    for case in cases:
        for field in ("title", "summary", "label", "subtype", "expect"):
            text = case.get(field) or ""
            if not text:
                continue
            source_len = len(normalize(text))
            for frag in find_hits(pn, text, WARN_N):
                if is_leak(len(frag), source_len, fail_n):
                    bad.append({"case": case.get("id"), "field": field,
                                "length": len(frag), "fragment": frag})
    return {"fail": bool(bad), "hits": bad[:20],
            "checked_cases": len(cases), "template_norm_chars": len(pn)}


def case_sources(case: dict) -> dict:
    """一条用例里所有不允许进入提示词的字段。"""
    return {
        "标题": case.get("title") or "",
        "采集/AI 摘要": case.get("summary") or "",
        "人工标注/期望": (case.get("label") or "") + (case.get("expect") or ""),
        "子类型": case.get("subtype") or "",
        "人工复核备注": case.get("review_note") or "",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="提示词泄露审计")
    ap.add_argument("--prompt", help="提示词文本文件")
    ap.add_argument("--cases", help="cases.json")
    ap.add_argument("--case-id", help="只审这一条")
    ap.add_argument("--template", action="store_true", help="把 prompt 当模板，扫全部用例")
    args = ap.parse_args(argv)

    prompt = open(args.prompt, encoding="utf-8").read()
    cases = json.load(open(args.cases, encoding="utf-8"))["cases"] if args.cases else []

    if args.template:
        rep = audit_template(prompt, cases)
    else:
        case = next((c for c in cases if c.get("id") == args.case_id), None) if args.case_id else None
        rep = audit(prompt, case_sources(case) if case else {})

    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 1 if rep["fail"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())