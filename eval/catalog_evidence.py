# -*- coding: utf-8 -*-
"""MaaS maas-catalog 的只读实体/KG证据。

只把安全字段（主体、别名、节点类型、置信度）转为内部消歧线索；
绝不把 background/caution/【内部·勿对外】写进摘要。
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

from modelname_map import BRAND_MODELS, brands_of

CATALOG_BASE = os.environ.get("MAAS_CATALOG_BASE", "https://maas.zhiruicx.com")
CATALOG_CALL = "/api/v1/projects/maas-catalog/tools/call"
UA = "carvlm-demo"


def call_tool(tool, arguments, ak, timeout=30):
    if not ak:
        raise RuntimeError("缺少 MaaS API key")
    body = json.dumps({"tool": tool, "arguments": arguments}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(CATALOG_BASE + CATALOG_CALL, data=body,
                                 headers={"Authorization": "Bearer " + ak, "Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = json.loads(r.read().decode("utf-8"))
    if int(payload.get("code", -1)) != 0:
        raise RuntimeError(str(payload.get("message") or "maas-catalog error")[:200])
    data = payload.get("data") or {}
    return data.get("structured_content") or data


def extract_queries(title="", digest="", body="", brand_mentions=None, max_queries=4):
    text = " ".join(str(x or "") for x in (title, digest, body))
    qs = []
    for m in re.finditer(r"#([^#\s]{2,24})", text):
        q = m.group(1).strip()
        if q and q not in qs:
            qs.append(q)
    for b in brand_mentions or []:
        for name in (b.get("brands") or []):
            if name and name not in qs:
                qs.append(str(name))
    # 去掉纯数字/纯英文噪声；保留品牌、梗、车型和中文短语。
    out = []
    brand_tokens = []
    for b in brand_mentions or []:
        brand_tokens.extend(b.get("brands") or [])
    for q in qs:
        if len(q) < 2 or re.fullmatch(r"[0-9A-Za-z_\-]+", q):
            continue
        if brands_of(q) or any(b in q for b in brand_tokens):
            out.append(q)
    for b in brand_tokens:
        if b and b not in out:
            out.append(b)
    return out[:max_queries]


def _brand_compatible(query, subject):
    qb = set(brands_of(query) or []); sb = set(brands_of(subject) or [])
    if qb and sb:
        return bool(qb & sb)
    if qb:
        return any(b in str(subject or "") for b in qb)
    if sb:
        return any(b in str(query or "") for b in sb)
    known = set(BRAND_MODELS.keys())
    if any(b in str(query or "") and b in str(subject or "") for b in known):
        return True
    return str(query or "") in str(subject or "") or str(subject or "") in str(query or "")


def _safe_alias_item(query, x):
    return {"query": query, "subject_name": x.get("subject_name") or "", "alias": x.get("alias") or "",
            "alias_type": x.get("alias_type") or "", "confidence": x.get("confidence"),
            "project_scope": x.get("project_scope") or "", "internal_only": False,
            "usage_policy": "仅作实体消歧，不把内部背景/黑称/ cautions 写进 human_summary"}


def _safe_entity_item(query, x):
    props = x.get("props") if isinstance(x.get("props"), dict) else {}
    return {"query": query, "name": x.get("name") or "", "node_type": x.get("node_type") or "",
            "project_scope": x.get("project_scope") or "", "status": x.get("status") or "",
            "alias_type": props.get("alias_type") or "", "confidence": props.get("confidence"),
            "internal_only": False}


def enrich_bundle(bundle, ak, max_queries=4):
    meta = bundle.get("metadata") or {}
    queries = extract_queries(meta.get("title") or "", meta.get("digest") or "", meta.get("body") or "",
                              bundle.get("brand_mentions") or [], max_queries=max_queries)
    out = {"enabled": True, "queries": queries, "scope_items": [], "alias_matches": [], "entity_matches": [], "errors": []}
    try:
        sc = call_tool("kg_scopes", {}, ak)
        out["scope_items"] = [{"project_scope": x.get("project_scope"), "node_count": x.get("node_count"), "alias_count": x.get("alias_count")} for x in (sc.get("items") or [])]
    except Exception as e:
        out["errors"].append("kg_scopes: " + str(e)[:160])
    seen_alias = set(); seen_entity = set()
    for q in queries:
        try:
            d = call_tool("kg_alias", {"q": q, "project_scope": "all", "status": "active", "page": 1, "size": 5}, ak)
            for x in (d.get("items") or [])[:5]:
                if not _brand_compatible(q, x.get("subject_name")):
                    continue
                it = _safe_alias_item(q, x)
                key = (it["subject_name"], it["alias"])
                if key not in seen_alias:
                    seen_alias.add(key); out["alias_matches"].append(it)
        except Exception as e:
            out["errors"].append("kg_alias(%s): %s" % (q, str(e)[:120]))
        try:
            d = call_tool("kg_search", {"q": q, "project_scope": "all", "status": "active", "page": 1, "size": 5}, ak)
            for x in (d.get("items") or []):
                if x.get("node_type") not in ("subject", "product", "alias", "platform"):
                    continue
                it = _safe_entity_item(q, x)
                key = (it["name"], it["node_type"])
                if key not in seen_entity:
                    seen_entity.add(key); out["entity_matches"].append(it)
        except Exception as e:
            out["errors"].append("kg_search(%s): %s" % (q, str(e)[:120]))
    out["alias_matches"] = out["alias_matches"][:12]
    out["entity_matches"] = out["entity_matches"][:12]
    out["stats"] = {"query_n": len(queries), "alias_n": len(out["alias_matches"]),
                    "entity_n": len(out["entity_matches"]), "error_n": len(out["errors"])}
    return out


def format_block(catalog, max_items=8):
    if not catalog:
        return ""
    lines = []
    for x in (catalog.get("alias_matches") or [])[:max_items]:
        lines.append("[platform_kg_alias] query=%s subject=%s alias_type=%s confidence=%s" % (
            x.get("query"), x.get("subject_name"), x.get("alias_type"), x.get("confidence")))
    for x in (catalog.get("entity_matches") or [])[:max_items]:
        lines.append("[platform_kg_entity] query=%s name=%s type=%s confidence=%s" % (
            x.get("query"), x.get("name"), x.get("node_type"), x.get("confidence")))
    return "\n".join(lines)
