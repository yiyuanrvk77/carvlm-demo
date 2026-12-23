# -*- coding: utf-8 -*-
"""MaaS API 只读客户端（2026-12-22 已实测）。

密钥只从环境变量读取，不写入仓库：
  $env:MAAS_API_KEY = "ak_..."
  python eval/maas_client.py --probe
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = os.environ.get("MAAS_BASE_URL", "https://maas.zhiruicx.com/api/v1").rstrip("/")


def _request(method: str, path: str, params: dict | None = None, body: dict | None = None) -> dict:
    key = os.environ.get("MAAS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("缺少 MAAS_API_KEY")
    url = BASE + path
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError("MaaS API 请求失败: %s" % str(e)[:300]) from e
    if int(payload.get("code", -1)) != 0:
        raise RuntimeError("MaaS API 返回错误: %s" % payload.get("message"))
    return payload.get("data") or {}


def list_tasks(page: int = 1, size: int = 20, **filters) -> dict:
    params = {"page": page, "page_size": size}
    params.update({k: v for k, v in filters.items() if v not in (None, "")})
    return _request("GET", "/tasks", params=params)


def get_task(task_id: str) -> dict:
    return _request("GET", "/tasks/" + urllib.parse.quote(task_id))


def get_task_image_recognition(task_id: str) -> dict:
    return _request("GET", "/tasks/" + urllib.parse.quote(task_id) + "/image-recognition")


def list_image_recognition_results(task_id: str = "", news_uuid: str = "", content_hash: str = "",
                                   page: int = 1, size: int = 50) -> dict:
    params = {"page": page, "size": size, "task_id": task_id, "news_uuid": news_uuid, "content_hash": content_hash}
    return _request("GET", "/image-recognition/results", params=params)


def list_image_recognition_entries(page: int = 1, size: int = 20) -> dict:
    return _request("GET", "/image-recognition/entries", params={"page": page, "size": size})


def list_voiceprint_entries(kind: str = "", page: int = 1, size: int = 20) -> dict:
    params = {"page": page, "size": size}
    if kind:
        params["kind"] = kind
    return _request("GET", "/voiceprint/entries", params=params)


def probe():
    tasks = list_tasks(1, 1)
    items = tasks.get("items") or []
    tid = str(items[0].get("task_id")) if items else ""
    out = {
        "base": BASE,
        "tasks_total": tasks.get("total"),
        "task_sample": {k: items[0].get(k) for k in ("task_id", "status", "news_uuid", "url")} if items else None,
        "task_image_recognition": get_task_image_recognition(tid) if tid else None,
        "image_results_total": list_image_recognition_results(size=1).get("total"),
        "image_library_total": list_image_recognition_entries(size=1).get("total"),
        "voiceprint_total": list_voiceprint_entries(size=1).get("total"),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true", help="只读探测任务/图像识别/声纹接口")
    ap.add_argument("--task", default="", help="查看任务详情")
    args = ap.parse_args(argv)
    if args.task:
        print(json.dumps(get_task(args.task), ensure_ascii=False, indent=1)[:12000])
        return 0
    if args.probe:
        probe()
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
