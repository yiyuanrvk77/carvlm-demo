# -*- coding: utf-8 -*-
"""前后对比抽检报告：同一条 MaaS 任务，左边是平台原分析，右边是现行策略。

为什么做这个：卢章的要求是「报告里要能看到原来的分析结果和现在的结果的差异，
并且附 MaaS 链接方便逐条点开对比」。原来只有一张数字表，抽检时没法定位。

数据来源：
  原分析  = MaaS 任务详情（ai_summary / analysis.facts / 逐帧 vlm_text），由 fetch_maas_detail.py 缓存
  现行    = eval/results 里现行策略的 answer（品牌 / facts / wheel_line / 判定）
  金标    = 5 批金标 xlsx（按标题对齐）

用法：
  python eval/fetch_maas_detail.py          # 先拉缓存
  python eval/build_compare_report.py       # 再生成报告
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metrics as M  # noqa: E402
import violations as VIO  # noqa: E402

RUNS = ["b5run_all", "b5xrun", "b3run", "importrun", "import123"]
CACHE = os.path.join(HERE, "maas-detail-cache.json")


def load_rows():
    rows, run_of = [], {}
    for run in RUNS:
        for r in M.ok_rows(M.load_rows(run)):
            cid = str(r.get("id"))
            if cid in run_of:
                continue
            run_of[cid] = run
            rows.append(r)
    return rows, run_of


def load_gold():
    """按标题存金标；同一标题出现在多批里就标成歧义，不硬配（金标表写 id 的批走 id）。"""
    # 只吃第五批这两份：本报告的 182 条里只有 b5-* 批次能靠标题可靠对齐；
    # 跨批金标（留出集/新增13）标题重复且标签不同，硬配会造出假精确率，宁可不报。
    files = [os.path.expanduser("~/Downloads/第五批-21条-金标-20261221-全填.xlsx"),
             os.path.join(ROOT, "第五批-新增13条-金标-20261221.xlsx")]
    gold, dup = {}, set()
    for p in files:
        try:
            g = M.load_gold(p)
        except Exception:
            continue
        for k, v in g.items():
            t = M._norm(v.get("title"))
            if not t:
                continue
            if t in gold and (gold[t].get("has"), gold[t].get("type")) != (v.get("has"), v.get("type")):
                dup.add(t)
            gold.setdefault(t, v)
    for t in dup:
        gold.pop(t, None)
    return gold


def load_links():
    maas = {}
    for fn in sorted(os.listdir(HERE)):
        if not fn.endswith(".json") or fn == "maas-detail-cache.json":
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


def frames_of(run, cid, k=8):
    base = os.path.join(HERE, "results", run, "frames", cid)
    files = []
    if not os.path.isdir(base):
        return []
    for r_, _, fs in os.walk(base):
        for f in sorted(fs):
            if f.lower().endswith((".jpg", ".png")):
                files.append(os.path.join(r_, f))
    files = sorted(files)
    if len(files) > k:
        step = len(files) / float(k)
        files = [files[min(len(files) - 1, int(i * step))] for i in range(k)]
    return [os.path.relpath(p, ROOT).replace("\\", "/") for p in files]


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace(chr(34), "&quot;"))


def analyze(rows, run_of, cache, gold, maas):
    # 同一标题在本集合里出现多次的，标题不能当唯一键（#理想进行曲 就有好几条），不配金标
    from collections import Counter
    title_count = Counter(M._norm(r.get("title")) for r in rows)
    items = []
    for r in rows:
        cid = str(r.get("id"))
        ans = M.parse_answer(r.get("answer") or "")
        brand = ((ans.get("subject") or {}).get("brand")) or "unknown"
        facts = [f for f in (ans.get("facts") or []) if isinstance(f, dict)]
        wl = [w for w in ((ans.get("geometry") or {}).get("wheel_line") or []) if isinstance(w, dict)]
        # 用当前规则重新抽，保证报告里的"现行"就是现在上线的口径（不用当时落盘的旧类型）
        types = VIO.types(ans)
        det = cache.get(cid) or {}
        nt = M._norm(r.get("title"))
        g = (gold.get(nt) or {}) if title_count.get(nt, 0) == 1 else {}
        has = str(g.get("has") or "").strip()
        # 差异标记
        flags = []
        if has == "有" and not types:
            flags.append("漏判")
        if has == "无" and types:
            flags.append("过判")
        if has == "有" and types and g.get("type") and not M.type_hit(g["type"], types, True):
            flags.append("类型不符")
        if not facts and not wl:
            flags.append("沉默")
        if str(brand).lower() in ("", "unknown"):
            flags.append("品牌未认出")
        items.append({
            "id": cid, "title": str(r.get("title") or ""), "run": run_of.get(cid, ""),
            "brand": str(brand), "facts": facts, "wl": wl, "types": types,
            "frames": frames_of(run_of.get(cid, ""), cid),
            "n_facts": len(facts), "n_wl": len(wl),
            "tokens": r.get("total_tokens"), "secs": r.get("total_s"),
            "maas": maas.get(cid, ""),
            "orig": det, "gold_has": has, "gold_type": str(g.get("type") or ""),
            "flags": flags,
        })
    items.sort(key=lambda x: (0 if ("漏判" in x["flags"] or "过判" in x["flags"]) else 1,
                              0 if "沉默" in x["flags"] else 1, x["id"]))
    return items


def summary(items):
    n = len(items)
    with_orig = [x for x in items if x["orig"]]
    orig_facts = [len(x["orig"].get("facts") or []) for x in with_orig]
    cur_facts = [x["n_facts"] for x in items]
    silent = sum(1 for x in items if "沉默" in x["flags"])
    brand_ok = sum(1 for x in items if x["brand"].lower() not in ("", "unknown"))
    labeled = [x for x in items if x["gold_has"] in ("有", "无")]
    tp = sum(1 for x in labeled if x["gold_has"] == "有" and x["types"])
    fn = sum(1 for x in labeled if x["gold_has"] == "有" and not x["types"])
    fp = sum(1 for x in labeled if x["gold_has"] == "无" and x["types"])
    tn = sum(1 for x in labeled if x["gold_has"] == "无" and not x["types"])
    return {
        "n": n, "with_orig": len(with_orig),
        "orig_facts_avg": round(sum(orig_facts) / max(1, len(orig_facts)), 1),
        "cur_facts_avg": round(sum(cur_facts) / max(1, n), 1),
        "orig_has_facts": sum(1 for v in orig_facts if v),
        "cur_has_facts": sum(1 for v in cur_facts if v),
        "silent": silent, "brand_ok": brand_ok,
        "labeled": len(labeled), "tp": tp, "fn": fn, "fp": fp, "tn": tn,
    }


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;font:13px/1.65 -apple-system,"Microsoft YaHei",sans-serif;color:#1d2129}
.top{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e6eb;padding:10px 18px;z-index:9}
.top h1{font-size:16px;margin:0 0 6px}
.wrap{max-width:1280px;margin:0 auto;padding:14px}
.sum{background:#fff;border:1px solid #e5e6eb;border-radius:6px;padding:10px 14px;margin-bottom:12px}
.sum table{border-collapse:collapse}.sum td{padding:2px 14px 2px 0;font-size:13px}
.sum b{color:#165dff}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:6px;margin:12px 0;padding:10px 12px}
.card h3{margin:0;font-size:13px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.id{background:#1f4e79;color:#fff;border-radius:3px;padding:0 6px;font-size:12px}
a.maas{background:#165dff;color:#fff;border-radius:3px;padding:0 6px;font-size:12px;text-decoration:none}
.flag{background:#fff1f0;border:1px solid #ffccc7;color:#cb2634;border-radius:3px;padding:0 5px;font-size:12px}
.flag.silent{background:#fff7e8;border-color:#ffd591;color:#d25f00}
.g2{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px}
.box{border:1px solid #e5e6eb;border-radius:4px;padding:8px 10px;background:#fafbfc}
.box h4{margin:0 0 4px;font-size:12px;color:#4e5969}
.box.old{background:#f7f9ff}.box.new{background:#f6fffa}
.q{color:#4e5969;font-size:12px;margin:2px 0}
.imgs{display:flex;gap:6px;overflow-x:auto;padding:4px 0}
.imgs img{height:96px;border-radius:3px}
.t{color:#86909c;font-size:12px}
.ck{color:#4e5969;font-size:12px;margin-right:12px}
"""


def render(items, sm):
    L = ["<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
         "<title>前后对比抽检报告</title><style>" + CSS + "</style></head><body>"]
    L.append("<div class=\"top\"><h1>前后对比抽检报告：原分析（MaaS）vs 现行策略</h1>")
    L.append("<label class=\"ck\"><input type=\"checkbox\" id=\"f_miss\">仅漏判/过判</label>")
    L.append("<label class=\"ck\"><input type=\"checkbox\" id=\"f_silent\">仅沉默</label>")
    L.append("<label class=\"ck\"><input type=\"checkbox\" id=\"f_brand\">仅品牌未认出</label>")
    L.append("<span id=\"cnt\" class=\"t\"></span></div>")
    L.append("<div class=\"wrap\">")
    L.append("<div class=\"sum\"><table>")
    L.append("<tr><td>用例</td><td><b>%d</b> 条（有 MaaS 原分析 %d 条）</td></tr>" % (sm["n"], sm["with_orig"]))
    L.append("<tr><td>信息量：原分析 facts</td><td>平均 <b>%s</b> 条，有 facts 的 %d/%d</td></tr>"
             % (sm["orig_facts_avg"], sm["orig_has_facts"], sm["with_orig"]))
    L.append("<tr><td>信息量：现行 facts</td><td>平均 <b>%s</b> 条，有 facts 的 %d/%d</td></tr>"
             % (sm["cur_facts_avg"], sm["cur_has_facts"], sm["n"]))
    L.append("<tr><td>无 facts 无轮线</td><td><b>%d</b> 条（%.1f%%）</td></tr>"
             % (sm["silent"], 100.0 * sm["silent"] / max(1, sm["n"])))
    L.append("<tr><td>品牌认出</td><td><b>%d</b>/%d（%.1f%%）</td></tr>"
             % (sm["brand_ok"], sm["n"], 100.0 * sm["brand_ok"] / max(1, sm["n"])))
    L.append("<tr><td>金标（可算 %d 条）</td><td>TP %d / FP %d / FN %d / TN %d</td></tr>"
             % (sm["labeled"], sm["tp"], sm["fp"], sm["fn"], sm["tn"]))
    L.append("</table></div>")
    for x in items:
        o = x["orig"]
        L.append("<section class=\"card\" data-flags=\"%s\">" % (",".join(x["flags"])))
        L.append("<h3><span class=\"id\">%s</span><span>%s</span>" % (esc(x["id"]), esc(x["title"][:48])))
        if x["maas"]:
            L.append("<a class=\"maas\" href=\"%s\" target=\"_blank\">MaaS 任务</a>" % esc(x["maas"]))
        for f in x["flags"]:
            cls = "flag silent" if f == "沉默" else "flag"
            L.append("<span class=\"%s\">%s</span>" % (cls, esc(f)))
        L.append("</h3>")
        L.append("<div class=\"t\">平台 %s ｜ 金标：%s %s ｜ 现行：%s ｜ tokens %s ｜ %ss</div>" % (
            esc(o.get("platform_name") or "-"), esc(x["gold_has"] or "-"), esc(x["gold_type"]),
            esc("/".join(x["types"]) or "无"), esc(x["tokens"]), esc(x["secs"])))
        L.append("<div class=\"g2\">")
        L.append("<div class=\"box old\"><h4>原分析（MaaS AI 摘要 %s）</h4>" % ("+%d 条 facts" % len(o.get("facts") or []) if o else ""))
        if o:
            L.append("<details><summary class=\"t\">展开 AI 摘要（%d 字）</summary><div class=\"q\">%s</div></details>"
                     % (len(o.get("ai_summary") or ""), esc(o.get("ai_summary"))))
            for f in (o.get("facts") or [])[:6]:
                L.append("<div class=\"q\">· %s</div>" % esc(f[:110]))
        else:
            L.append("<div class=\"q\">（没有拉到原分析）</div>")
        L.append("</div>")
        L.append("<div class=\"box new\"><h4>现行策略</h4>")
        L.append("<div class=\"q\">品牌：<b>%s</b>；判定：%s</div>" % (esc(x["brand"]), esc("/".join(x["types"]) or "无")))
        for f in x["facts"][:6]:
            L.append("<div class=\"q\">· [帧%s] %s</div>" % (esc(f.get("frames")), esc(str(f.get("quote") or "")[:110])))
        for w in x["wl"][:4]:
            L.append("<div class=\"q\">· 轮线 %s/%s/%s 帧%s</div>"
                     % (esc(w.get("wheel")), esc(w.get("line")), esc(w.get("side")), esc(w.get("frame"))))
        L.append("</div></div>")
        if x["frames"]:
            L.append("<div class=\"imgs\">" + "".join("<img loading=\"lazy\" src=\"%s\">" % p for p in x["frames"]) + "</div>")
        L.append("</section>")
    L.append("</div><script>")
    L.append("const cards=[...document.querySelectorAll('.card')];")
    L.append("function flt(){const m=document.getElementById('f_miss').checked,s=document.getElementById('f_silent').checked,b=document.getElementById('f_brand').checked;let n=0;")
    L.append("cards.forEach(c=>{const f=(c.dataset.flags||'').split(',');let show=true;")
    L.append("if(m)show=show&&(f.includes('漏判')||f.includes('过判'));if(s)show=show&&f.includes('沉默');if(b)show=show&&f.includes('品牌未认出');")
    L.append("c.style.display=show?'':'none';if(show)n++;});document.getElementById('cnt').textContent='显示 '+n+' / '+cards.length;}")
    L.append("['f_miss','f_silent','f_brand'].forEach(id=>document.getElementById(id).onchange=flt);flt();")
    L.append("</script></body></html>")
    return "\n".join(L)


def write_csv(items, path):
    import csv
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["用例", "标题", "平台", "MaaS", "金标", "金标类型", "现行品牌",
                    "原facts数", "现行facts数", "现行判定", "标记"])
        for x in items:
            o = x["orig"]
            w.writerow([x["id"], x["title"], o.get("platform_name") or "", x["maas"],
                        x["gold_has"], x["gold_type"], x["brand"],
                        len(o.get("facts") or []), x["n_facts"],
                        "/".join(x["types"]), "/".join(x["flags"])])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-html", default="前后对比抽检-带MaaS-20261221.html")
    ap.add_argument("--out-csv", default="前后对比抽检-带MaaS-20261221.csv")
    args = ap.parse_args(argv)
    rows, run_of = load_rows()
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    items = analyze(rows, run_of, cache, load_gold(), load_links())
    sm = summary(items)
    html = render(items, sm)
    open(os.path.join(ROOT, args.out_html), "w", encoding="utf-8").write(html)
    write_csv(items, os.path.join(ROOT, args.out_csv))
    print("用例 %d ｜ 原分析缓存 %d ｜ 沉默 %d ｜ 品牌认出 %d" % (sm["n"], sm["with_orig"], sm["silent"], sm["brand_ok"]))
    print("原分析 facts 平均 %s ｜ 现行 facts 平均 %s" % (sm["orig_facts_avg"], sm["cur_facts_avg"]))
    print("金标 %d 条：TP %d FP %d FN %d TN %d" % (sm["labeled"], sm["tp"], sm["fp"], sm["fn"], sm["tn"]))
    print("已写 %s / %s（%.0f KB）" % (args.out_html, args.out_csv, os.path.getsize(os.path.join(ROOT, args.out_html)) / 1024))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
