# -*- coding: utf-8 -*-
"""证据召回集的链接清单：哪些有 MaaS 任务、哪些只有原视频链接、哪些待导入。

为什么单独出：标注和抽检都要点回平台看原视频。MaaS 任务里能看帧+任务信息，
原链接（抖音/小红书）只是来源。没有 MaaS 的案例不能假装有，要单独列出来决定是否导入
（导入走管理员后台，1 元/条）。

用法：
  python eval/evidence_links.py --runs b5run_all,b5xrun,b3run,importrun,import123
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402


def load_links():
    """把所有 cases json 里的 id → maas_task / url 收起来。"""
    maas, urls = {}, {}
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
            if not isinstance(c, dict):
                continue
            cid = c.get("id")
            if not cid:
                continue
            if c.get("maas_task"):
                maas.setdefault(cid, c["maas_task"])
            if c.get("url"):
                urls.setdefault(cid, c["url"])
    return maas, urls


def build(runs):
    rows = []
    for run in [x for x in runs.split(",") if x]:
        rows.extend(M.ok_rows(M.load_rows(run)))
    rows = M.dedupe(rows)
    maas, urls = load_links()
    out = []
    for i, r in enumerate(rows, 1):
        cid = str(r.get("id"))
        if cid in maas:
            kind, link = "MaaS", maas[cid]
        elif cid in urls:
            kind, link = "原链接", urls[cid]
        else:
            kind, link = "无", ""
        out.append({"idx": i, "id": cid, "title": str(r.get("title") or ""),
                    "kind": kind, "link": link,
                    "types": "/".join(r.get("violation_types") or [])})
    return out


def render_md(items):
    n_maas = sum(1 for x in items if x["kind"] == "MaaS")
    n_src = sum(1 for x in items if x["kind"] == "原链接")
    n_none = sum(1 for x in items if x["kind"] == "无")
    L = ["# 证据召回集链接清单（%d 条唯一用例）" % len(items), "",
         "| 链接类型 | 条数 | 说明 |", "|---|---|---|",
         "| MaaS 任务 | %d | 能看平台帧与任务信息 |" % n_maas,
         "| 仅原视频链接 | %d | 抖音/小红书直下，**没导进 MaaS**，只能看来源 |" % n_src,
         "| 都没有 | %d | 异常，需要人工找来源 |" % n_none, "",
         "> 没有 MaaS 的案例要补任务只能走管理员后台导入（1 元/条），待导入 URL 清单见同名 .txt。", "",
         "| # | 用例 | 链接类型 | 标题 | 系统判定 | 链接 |", "|---|---|---|---|---|---|"]
    for x in items:
        link = x["link"]
        shown = ("[MaaS](%s)" % link) if x["kind"] == "MaaS" and link else (
            ("[原链接](%s)" % link) if link else "-")
        L.append("| %d | %s | %s | %s | %s | %s |" % (
            x["idx"], x["id"], x["kind"], x["title"][:28], x["types"] or "-", shown))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="b5run_all,b5xrun,b3run,importrun,import123")
    ap.add_argument("--out-md", default="")
    ap.add_argument("--out-csv", default="")
    ap.add_argument("--pending-txt", default="", help="没有 MaaS 的案例 URL 清单（待导入）")
    args = ap.parse_args(argv)
    items = build(args.runs)
    md = render_md(items)
    head = md.split("\n\n")
    print(head[0])
    if len(head) > 1:
        print("\n".join(head[1].split("\n")[:8]))
    if args.out_md:
        open(os.path.join(ROOT, args.out_md), "w", encoding="utf-8").write(md + "\n")
        print("已写 " + args.out_md)
    if args.out_csv:
        import csv
        with open(os.path.join(ROOT, args.out_csv), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["序号", "用例", "链接类型", "标题", "链接", "系统判定"])
            for x in items:
                w.writerow([x["idx"], x["id"], x["kind"], x["title"], x["link"], x["types"]])
        print("已写 " + args.out_csv)
    if args.pending_txt:
        pend = [x for x in items if x["kind"] == "原链接"]
        with open(os.path.join(ROOT, args.pending_txt), "w", encoding="utf-8") as f:
            f.write("# 证据召回集里没有 MaaS 任务的案例（%d 条），待管理员后台导入（1 元/条）\n" % len(pend))
            f.write("# 格式：用例\t原链接\t标题\n")
            for x in pend:
                f.write("%s\t%s\t%s\n" % (x["id"], x["link"], x["title"]))
        print("已写 " + args.pending_txt + "（%d 条）" % len(pend))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
