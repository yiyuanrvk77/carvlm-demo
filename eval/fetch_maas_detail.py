# -*- coding: utf-8 -*-
"""拉取 182 条证据召回集的 MaaS 任务详情，落缓存（前后对比报告用）。

为什么存缓存：报告要放「原分析」这一栏（平台 ai_summary / analysis.facts / 逐帧 vlm_text），
182 条每次现拉要 3 分钟且依赖网络；缓存一次，重渲染不重拉。

用法：
  python eval/fetch_maas_detail.py            # 只拉缺的
  python eval/fetch_maas_detail.py --force    # 全量重拉
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402

BASE = "https://maas.zhiruicx.com"
CACHE = os.path.join(HERE, "maas-detail-cache.json")
RUNS = "b5run_all,b5xrun,b3run,importrun,import123"


def task_links():
    maas = {}
    for fn in sorted(os.listdir(HERE)):
        if not fn.endswith(".json"):
            continue
        try:
            d = json.load(open(os.path.join(HERE, fn), encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        for c in d.get("cases", []) or []:
            if isinstance(c, dict) and c.get("id") and c.get("maas_task"):
                maas.setdefault(c["id"], c["maas_task"])
    return maas


def get_task(task_id, ak):
    req = urllib.request.Request(BASE + "/api/v1/tasks/" + task_id,
                                 headers={"Authorization": "Bearer " + ak, "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=RUNS)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    ak = os.environ.get("ARK_API_KEY", "")
    if not ak:
        print("缺 ARK_API_KEY")
        return 2
    rows = []
    for run in [x for x in args.runs.split(",") if x]:
        rows.extend(M.ok_rows(M.load_rows(run)))
    rows = M.dedupe(rows)
    maas = task_links()
    cache = {}
    if os.path.exists(CACHE) and not args.force:
        cache = json.load(open(CACHE, encoding="utf-8"))
    todo = [r["id"] for r in rows if r["id"] in maas and r["id"] not in cache]
    print("用例 %d，有任务链接 %d，待拉 %d" % (len(rows), sum(1 for r in rows if r["id"] in maas), len(todo)))
    ok = fail = 0
    for i, cid in enumerate(todo, 1):
        task_id = str(maas[cid]).rstrip("/").split("/tasks/")[-1]
        try:
            d = get_task(task_id, ak)
        except Exception as e:
            fail += 1
            print("  [%d/%d] %s 失败：%s" % (i, len(todo), cid, str(e)[:80]))
            continue
        data = d.get("data") or {}
        res = data.get("result") or {}
        analysis = res.get("analysis") or {}
        if isinstance(analysis, str):
            try:
                analysis = json.loads(analysis)
            except Exception:
                analysis = {}
        if not isinstance(analysis, dict):
            analysis = {}
        cache[cid] = {
            "task_id": task_id,
            "status": data.get("status"),
            "title": res.get("title"),
            "platform_name": res.get("platform_name"),
            "ai_summary": (res.get("ai_summary") or "")[:4000],
            "facts": [str(x) for x in (analysis.get("facts") or [])][:20],
            "tags": analysis.get("tags") or [],
            "scene": analysis.get("scene"),
            "frame_count": res.get("frame_count"),
            "analysed_at": res.get("analysed_at"),
            "stages_done": sorted(k for k, v in (res.get("stages") or {}).items() if v == "done"),
        }
        ok += 1
        if i % 20 == 0:
            print("  [%d/%d] ok=%d fail=%d" % (i, len(todo), ok, fail))
            json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
        time.sleep(0.15)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    print("完成：新增 %d，失败 %d，缓存共 %d" % (ok, fail, len(cache)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
