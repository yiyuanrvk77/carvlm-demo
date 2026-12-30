# -*- coding: utf-8 -*-
"""回写 A2 crop 复核决策：把复核页导出的 decisions JSON 应用到候选清单。

状态映射：
  approved -> ready
  rejected -> rejected
  pending  -> candidate_needs_review

安全约束：
  - schema_version 必须是 2，且必须携带 reviewer；
  - decisions 必须绑定候选清单 generated_at，并逐张携带 crop_sha256；
  - 清单版本、候选 key、decision、crop 文件存在性或内容哈希任一不匹配，整批报错不落盘；
  - 只修改 decisions 中出现的候选；未出现的候选保持原状；
  - 默认原子覆盖 --candidates；可用 --out 写副本，或用 --dry-run 预演。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import os
import sys
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CANDIDATES = os.path.join(HERE, "a2_crop_candidates_20261230.json")
ALLOWED_DECISIONS = ("pending", "approved", "rejected")
STATUS_BY_DECISION = {"pending": "candidate_needs_review", "approved": "ready", "rejected": "rejected"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$", re.I)


class ReviewApplyError(ValueError):
    pass


def candidate_key(item):
    return "%s|%s|%s" % (item.get("case_id"), item.get("frame_index"), item.get("subject_label"))


def _load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def crop_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_payload(payload):
    if not isinstance(payload, dict):
        raise ReviewApplyError("decisions JSON 顶层必须是对象")
    schema = payload.get("schema_version")
    if schema != 2:
        raise ReviewApplyError("仅支持 decisions schema_version=2；请重新生成复核页并导出")
    reviewer = payload.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ReviewApplyError("decisions JSON 缺少非空 reviewer（复核人）")
    candidates_generated_at = payload.get("candidates_generated_at")
    if not isinstance(candidates_generated_at, str) or not candidates_generated_at.strip():
        raise ReviewApplyError("decisions JSON 缺少 candidates_generated_at（候选清单版本）")
    decisions = payload.get("decisions")
    if not isinstance(decisions, dict):
        raise ReviewApplyError("decisions JSON 缺少对象字段 decisions")
    out = {}
    for key, value in decisions.items():
        if not isinstance(key, str) or not key:
            raise ReviewApplyError("decisions key 必须是非空字符串")
        if not isinstance(value, dict):
            raise ReviewApplyError("候选 %s 的决策必须是对象" % key)
        decision = value.get("decision")
        if decision not in ALLOWED_DECISIONS:
            raise ReviewApplyError("候选 %s 的 decision 非法: %r" % (key, decision))
        note = value.get("note", "")
        if note is None:
            note = ""
        if not isinstance(note, str):
            raise ReviewApplyError("候选 %s 的 note 必须是字符串" % key)
        crop_hash = value.get("crop_sha256")
        if not isinstance(crop_hash, str):
            raise ReviewApplyError("候选 %s 缺少 crop_sha256" % key)
        crop_hash = crop_hash.strip().lower()
        if not SHA256_RE.fullmatch(crop_hash):
            raise ReviewApplyError("候选 %s 的 crop_sha256 格式非法" % key)
        out[key] = {"decision": decision, "note": note, "crop_sha256": crop_hash}
    return {
        "schema_version": 2,
        "reviewer": reviewer.strip(),
        "candidates_generated_at": candidates_generated_at.strip(),
        "decisions_generated_at": payload.get("generated_at") if isinstance(payload.get("generated_at"), str) else None,
        "decisions": out,
    }


def _short_keys(keys, limit=3):
    keys = list(keys)
    shown = keys[:limit]
    suffix = " 等共 %d 个" % len(keys) if len(keys) > limit else ""
    return ", ".join(shown) + suffix


def apply_decisions(data, payload, *, root=None, verify_files=True, applied_at=None):
    if not isinstance(data, dict) or not isinstance(data.get("crops"), dict):
        raise ReviewApplyError("候选 JSON 缺少对象字段 crops")
    payload_data = normalize_payload(payload)
    decisions = payload_data["decisions"]
    current_generated_at = data.get("generated_at") if isinstance(data.get("generated_at"), str) else ""
    if current_generated_at.strip() != payload_data["candidates_generated_at"]:
        raise ReviewApplyError("候选清单版本不匹配：决策基于 %r，当前清单为 %r" % (payload_data["candidates_generated_at"], current_generated_at))
    work = copy.deepcopy(data)
    crops = work["crops"]
    by_key = {}
    for item in crops.values():
        if not isinstance(item, dict):
            raise ReviewApplyError("候选 JSON 的 crops 值必须是对象")
        key = candidate_key(item)
        if key in by_key:
            raise ReviewApplyError("候选 key 重复: %s" % key)
        by_key[key] = item
    unknown = sorted(k for k in decisions if k not in by_key)
    if unknown:
        raise ReviewApplyError("decisions 含未知候选 key: %s" % _short_keys(unknown))
    root_dir = ROOT if root is None else root
    if verify_files:
        missing = []
        mismatched = []
        for key, d in decisions.items():
            crop_path = by_key[key].get("crop_path")
            full = os.path.join(root_dir, crop_path) if crop_path else ""
            if not crop_path or not os.path.isfile(full):
                missing.append(key)
                continue
            if crop_sha256(full) != d["crop_sha256"]:
                mismatched.append(key)
        if missing:
            raise ReviewApplyError("决策绑定的 crop 文件不存在: %s" % _short_keys(missing))
        if mismatched:
            raise ReviewApplyError("候选 crop 内容已变化，决策版本不匹配: %s" % _short_keys(mismatched))
    applied_at = applied_at or datetime.now(timezone.utc).isoformat()
    counts = {"approved": 0, "rejected": 0, "pending": 0, "unchanged": 0}
    for key, item in crops.items():
        ck = candidate_key(item)
        if ck not in decisions:
            counts["unchanged"] += 1
            continue
        d = decisions[ck]
        decision = d["decision"]
        counts[decision] += 1
        item["status"] = STATUS_BY_DECISION[decision]
        review = {
            "decision": decision,
            "note": d["note"],
            "reviewer": payload_data["reviewer"],
            "crop_sha256": d["crop_sha256"],
            "candidates_generated_at": payload_data["candidates_generated_at"],
            "applied_at": applied_at,
        }
        if payload_data["decisions_generated_at"]:
            review["decisions_generated_at"] = payload_data["decisions_generated_at"]
        item["review"] = review
    status_counts = {}
    for item in crops.values():
        status = str(item.get("status") or "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1
    status_counts = dict(sorted(status_counts.items()))
    summary = {
        "schema_version": 2,
        "applied_at": applied_at,
        "reviewer": payload_data["reviewer"],
        "candidates_generated_at": payload_data["candidates_generated_at"],
        "decisions_generated_at": payload_data["decisions_generated_at"],
        "decisions_seen": len(decisions),
        "counts": counts,
        "status_counts": status_counts,
    }
    work["review_applied_at"] = applied_at
    work["review_summary"] = summary
    return work, summary


def write_json_atomic(path, data):
    target = os.path.abspath(path)
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".a2_review_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description="回写 A2 crop 复核决策 JSON")
    ap.add_argument("decisions", help="复核页导出的 a2_crop_decisions.json")
    ap.add_argument("--candidates", default=CANDIDATES, help="待回写的候选 JSON")
    ap.add_argument("--out", default=None, help="输出路径（默认覆盖 --candidates）")
    ap.add_argument("--dry-run", action="store_true", help="只校验并打印汇总，不写文件")
    args = ap.parse_args(argv)
    try:
        data = _load_json(args.candidates)
        payload = _load_json(args.decisions)
        updated, summary = apply_decisions(data, payload, root=ROOT, verify_files=True)
    except (OSError, json.JSONDecodeError, ReviewApplyError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2
    out_path = args.out or args.candidates
    if not args.dry_run:
        try:
            write_json_atomic(out_path, updated)
        except OSError as e:
            print("ERROR: %s" % e, file=sys.stderr)
            return 2
    result = {
        "dry_run": bool(args.dry_run),
        "out": os.path.abspath(out_path),
        "reviewer": summary["reviewer"],
        "candidates_generated_at": summary["candidates_generated_at"],
        "decisions_seen": summary["decisions_seen"],
        "counts": summary["counts"],
        "status_counts": summary["status_counts"],
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
