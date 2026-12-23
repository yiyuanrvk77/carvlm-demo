# -*- coding: utf-8 -*-
"""把 149 条活跃样本逐条映射为事件级 schema v2，统计“一条内容 → N 个主体”的落地面。

只读 MaaS；输出 _cases_v2_149.json + 统计。
"""
from __future__ import annotations

import collections, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from maas_to_case_v2 import to_case  # noqa: E402

KEY = os.environ.get("MAAS_API_KEY", "").strip()


def fetch(tid):
    req = urllib.request.Request("https://maas.zhiruicx.com/api/v1/tasks/" + tid,
                                 headers={"Authorization": "Bearer " + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())["data"]["result"]


def main():
    if not KEY:
        print("缺少 MAAS_API_KEY")
        return 2
    cache = json.load(open(os.path.join(HERE, "maas-detail-cache.json"), encoding="utf-8"))
    down = set((json.load(open(os.path.join(ROOT, "下架清单-20261221.json"), encoding="utf-8")) or {}).get("ids") or [])
    stat = collections.Counter()
    cases = []
    for cid, v in sorted(cache.items()):
        if cid in down:
            continue
        tid = v.get("task_id")
        if not tid:
            stat["no_task"] += 1
            continue
        try:
            res = fetch(tid)
        except Exception:
            stat["fetch_err"] += 1
            continue
        c = to_case(cid, res)
        cases.append(c)
        n_sub = len(c["subjects"])
        n_car = sum(1 for s in c["subjects"] if s["entity_type"] == "目标车")
        n_ppl = sum(1 for s in c["subjects"] if s["entity_type"] == "人物")
        n_ev = len(c["events"])
        mapped = sum(1 for e in c["events"] if e.get("subject_id"))
        stat["cases"] += 1
        stat["multi_car"] += 1 if n_car > 1 else 0
        stat["has_car"] += 1 if n_car >= 1 else 0
        stat["has_event"] += 1 if n_ev >= 1 else 0
        stat["all_events_mapped"] += 1 if (n_ev and mapped == n_ev) else 0
        stat["events_total"] += n_ev
        stat["events_mapped"] += mapped
        stat["subjects_total"] += n_sub
        stat["primary_ok"] += 1 if sum(1 for s in c["subjects"] if s["is_primary"]) == 1 else 0
    out = {"stat": dict(stat), "cases": cases}
    p = os.path.join(ROOT, "_cases_v2_149.json")
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    s = stat
    n = max(1, s["cases"])
    print(json.dumps({"stat": dict(s)}, ensure_ascii=False, indent=1))
    print("样本 %d；有车主体的 %d；多车同框 %d (%.1f%%)" % (s["cases"], s["has_car"], s["multi_car"], 100*s["multi_car"]/n))
    print("有事件的 %d；事件全部能对到主体的 %d" % (s["has_event"], s["all_events_mapped"]))
    print("事件总数 %d，能对到 subject 的 %d = %.1f%%" % (s["events_total"], s["events_mapped"], 100*s["events_mapped"]/max(1,s["events_total"])))
    print("主体总数 %d；每案恰好 1 个主要主体 %d/%d" % (s["subjects_total"], s["primary_ok"], s["cases"]))
    print("written", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
