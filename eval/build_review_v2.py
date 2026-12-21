# -*- coding: utf-8 -*-
"""验收抽检报告 v2：每条用例同时给出「平台原分析 / 现行分析 / 人工标注」三块，便于前后对比抽检。

卢章的要求：
  · 不能只看数字，要能抽检 → 每条给前后两版分析 + 帧（帧数对齐任务，最多 24）+ MaaS 链接；
  · 要能看出「规则漂移」还是「真从分析里提取了有效信息」→ 左平台原分析、右现行、底下人工标注裁决；
  · 准确率和召回率都要看 → 已标注的条目标 ✓/✗，顶栏给筛选（漏判/过判/可引用性错/沉默/未标注）。
"""
from __future__ import annotations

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
MAX_FRAMES = 24


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def load_rows():
    rows = {}
    for run in RUNS:
        p = os.path.join(HERE, "results", run)
        if not os.path.isdir(p):
            continue
        for r in M.ok_rows(M.load_rows(p)):
            rows.setdefault(str(r["id"]), r)
    return rows


def frames_of(cid):
    out = []
    for run in RUNS:
        d = os.path.join(HERE, "results", run, "frames", cid)
        if os.path.isdir(d):
            out += sorted(glob.glob(os.path.join(d, "*.jpg")))
    return out[:MAX_FRAMES]


def main():
    cases = {}
    try:
        v2 = json.load(open(os.path.join(ROOT, "回归集-20261221-v2.json"), encoding="utf-8"))
        for c in v2["cases"]:
            cases[str(c["id"])] = c
    except Exception:
        pass
    down = set()
    try:
        down = set(json.load(open(os.path.join(ROOT, "下架清单-20261221.json"), encoding="utf-8")).get("ids") or [])
    except Exception:
        pass
    labels = json.load(open(os.path.join(ROOT, "证据召回-标注-总表-20261221.json"), encoding="utf-8"))
    rows = load_rows()
    try:
        detail = json.load(open(os.path.join(HERE, "maas-detail-cache.json"), encoding="utf-8"))
    except Exception:
        detail = {}
    maas = {}
    for fn in ("b5-all-cases.json", "b5x-cases.json", "batch3-new.json", "cases-all.json",
               "import-done.json", "import-all.json", "heldout-cases.json"):
        p = os.path.join(HERE, fn)
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        for c in (d.get("cases") or []):
            if c.get("maas_task"):
                maas.setdefault(c["id"], c["maas_task"])
    cards, meta = [], []
    for cid, r in sorted(rows.items()):
        if cid in down:
            continue
        ans = M.parse_answer(r.get("answer") or "")
        brand = str((ans.get("subject") or {}).get("brand") or "unknown")
        facts = [f for f in (ans.get("facts") or []) if isinstance(f, dict)]
        wl = [w for w in ((ans.get("geometry") or {}).get("wheel_line") or []) if isinstance(w, dict)]
        types = VIO.types(ans)
        silent = not facts and not wl
        lab = labels.get(cid) or {}
        c = cases.get(cid) or {}
        # 人工裁决后的金标（事实层）：优先用标注裁决，其次用回归集金标
        gh = str(c.get("gold_has") or "")
        _dec = str(lab.get("decision") or "")
        _act = str(lab.get("act") or "")
        if _dec == "unclear":
            gh = ""
        elif _act in ("有", "无"):
            gh = _act
        verdict = ""
        if gh == "有":
            verdict = "TP" if types else "FN"
        elif gh == "无":
            verdict = "FP" if types else "TN"
        cite_v = str(lab.get("cite") or "")
        disp = str(lab.get("dispose") or "")
        dt = detail.get(cid) or {}
        plat_facts = dt.get("facts") or []
        plat_sum = str(dt.get("ai_summary") or "")
        def _pitem(f):
            if isinstance(f, dict):
                return str(f.get("quote") or f.get("desc") or f.get("text") or f)
            return str(f)

        pf = "".join("<li>%s</li>" % esc(_pitem(f)[:120]) for f in plat_facts[:8]) or "<li>（无）</li>"
        cf = "".join("<li>%s<span class='fr'>帧%s</span></li>" % (
            esc(str(f.get("quote"))[:110]), f.get("frames")) for f in facts[:8]) or "<li>（无）</li>"
        cw = "；".join("%s/%s/%s/帧%s" % (w.get("wheel"), w.get("line"), w.get("side"), w.get("frame"))
                      for w in wl[:6]) or "（无）"
        imgs = "".join('<img data-src="%s" loading="lazy">' % esc(p) for p in frames_of(cid))
        tag = {"TP": "ok", "FP": "bad", "FN": "warn", "TN": "ok"}.get(verdict, "na")
        cite_cls = {"对": "ok", "部分": "warn", "错": "bad"}.get(cite_v, "na")
        link = '<a class="maas" href="%s" target="_blank">MaaS</a>' % esc(maas[cid]) if maas.get(cid) else ""
        plat_sum_short = plat_sum[:260] + ("…" if len(plat_sum) > 260 else "")
        plat_tags = " ".join(str(t) for t in (dt.get("tags") or [])[:8])
        plat_scene = str(dt.get("scene") or "")
        cards.append("""<section class="card" data-v="%s" data-silent="%d" data-lab="%d" data-cite="%s" data-brand="%s">
  <header><b>%s</b>%s<span class="t">%s</span>
    <span class="tag %s">%s</span>%s%s%s</header>
  <div class="cmp">
    <div class="pane plat"><h4>平台原分析（旧）</h4><div class="sum">%s</div><div class="wl">标签：%s｜场景：%s</div><ul>%s</ul></div>
    <div class="pane cur"><h4>现行策略（新）</h4><div class="kv">品牌 <b>%s</b>｜判定 <b>%s</b>｜facts %d｜轮线 %d</div><ul>%s</ul><div class="wl">%s</div></div>
  </div>
  <div class="human"><span class="tag %s">人工事实 %s</span><span class="tag %s">可引用性 %s</span><span class="tag na">处置 %s</span><span class="note">%s</span></div>
  <div class="imgs">%s</div>
</section>""" % (verdict, 1 if silent else 0, 1 if lab else 0, cite_v, brand,
                 cid, link, esc((c.get("title") or r.get("title") or "")[:48]),
                 tag, verdict or "未标注",
                 "<span class='tag warn'>沉默</span>" if silent else "",
                 ("<span class='tag warn'>读到品牌</span>" if brand not in ("unknown", "") else ""),
                 ("<span class='tag bad'>车标错</span>" if lab.get("brand_ok") == "错" else ""),
                 esc(plat_sum_short), esc(plat_tags or "-"), esc(plat_scene or "-"), pf, esc(brand), esc("/".join(types) or "无"), len(facts), len(wl), cf, esc(cw),
                 tag, esc(gh or "未标"), cite_cls, esc(cite_v or "-"), esc(disp or "-"), esc(str(lab.get("note") or "")[:60]),
                 imgs))
        meta.append((cid, verdict, silent, bool(lab), cite_v))
    n = len(meta)
    n_lab = sum(1 for m in meta if m[3])
    n_tp = sum(1 for m in meta if m[1] == "TP")
    n_fp = sum(1 for m in meta if m[1] == "FP")
    n_fn = sum(1 for m in meta if m[1] == "FN")
    n_silent = sum(1 for m in meta if m[2])
    H = ["""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>验收抽检：平台原分析 vs 现行策略</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;font:13px/1.7 -apple-system,"Microsoft YaHei",sans-serif;color:#1d2129}
.top{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e6eb;padding:8px 16px;z-index:9}
.top h1{font-size:15px;margin:0 0 4px}.top .st{color:#4e5969;font-size:12px}
.top .btns{margin-top:6px;display:flex;gap:6px;flex-wrap:wrap}
.top button{padding:3px 10px;border:1px solid #c9cdd4;background:#fff;border-radius:12px;cursor:pointer;font-size:12px}
.top button.on{background:#165dff;color:#fff;border-color:#165dff}
.wrap{max-width:1200px;margin:0 auto;padding:12px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:6px;margin-bottom:12px;padding:10px 12px}
.card header{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.card header .t{color:#4e5969;font-size:12px;flex:1}
.tag{border-radius:3px;padding:0 5px;font-size:11.5px;white-space:nowrap;background:#f2f3f5;color:#4e5969}
.tag.ok{background:#f6ffed;color:#237804;border:1px solid #b7eb8f}
.tag.warn{background:#fff7e8;color:#d25f00;border:1px solid #ffd591}
.tag.bad{background:#fff1f0;color:#cb2634;border:1px solid #ffccc7}
.cmp{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.pane{border:1px solid #f0f1f3;border-radius:5px;padding:8px 10px;background:#fcfcfd}
.pane h4{margin:0 0 6px;font-size:12px;color:#86909c;font-weight:normal}
.pane ul{margin:4px 0;padding-left:16px}.pane li{font-size:12.5px;margin-bottom:2px}
.sum{font-size:12px;color:#4e5969;max-height:96px;overflow:auto}
.kv{font-size:12.5px}.wl{font-size:12px;color:#86909c}
.fr{color:#86909c;font-size:11px;margin-left:4px}
.human{margin:8px 0;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.note{color:#86909c;font-size:12px}
.imgs{display:flex;gap:4px;overflow-x:auto;padding:2px 0}
.imgs img{height:110px;border-radius:3px;background:#f2f3f5}
a.maas{font-size:12px;color:#165dff}
.hide{display:none}
</style></head><body>""",]
    H.append('<div class="top"><h1>验收抽检：平台原分析（旧） vs 现行策略（新）</h1>')
    H.append('<div class="st">共 %d 条（已剔除下架 33 条）｜已标注 %d 条：TP %d / FP %d / FN %d｜沉默 %d；左边是平台原分析，右边是现行，底部是人工标注与帧，供逐条抽检</div>' % (
             n, n_lab, n_tp, n_fp, n_fn, n_silent))
    for label, key in (("全部", "all"), ("仅已标注", "lab"), ("漏判 FN", "fn"), ("过判 FP", "fp"),
                       ("可引用性错", "citebad"), ("沉默", "silent"), ("未标注", "unlab")):
        H.append('<button data-f="%s">%s</button>' % (key, label))
    H.append('</div><div class="wrap">')
    H += cards
    H.append("""</div><script>
const cards = [...document.querySelectorAll(".card")];
let cur = "all";
function apply() {
  cards.forEach(c => {
    const v = c.dataset.v, s = c.dataset.silent === "1", l = c.dataset.lab === "1";
    let show = true;
    if (cur === "lab") show = l;
    else if (cur === "unlab") show = !l;
    else if (cur === "fn") show = v === "FN";
    else if (cur === "fp") show = v === "FP";
    else if (cur === "silent") show = s;
    else if (cur === "citebad") show = c.dataset.cite === "错";
    c.classList.toggle("hide", !show);
    if (show && !c.dataset.loaded) {
      c.dataset.loaded = "1";
      c.querySelectorAll("img[data-src]").forEach(im => { im.src = im.dataset.src; });
    }
  });
}
document.querySelectorAll(".top button").forEach(b => {
  if (b.dataset.f === "all") b.classList.add("on");
  b.onclick = () => { document.querySelectorAll(".top button").forEach(x => x.classList.remove("on"));
    b.classList.add("on"); cur = b.dataset.f; apply(); };
});
apply();
</script></body></html>""")
    out = os.path.join(ROOT, "验收抽检-前后对比-20261221.html")
    open(out, "w", encoding="utf-8").write("".join(H))
    print("已写 %s（%d 条，已标注 %d，TP%d FP%d FN%d，沉默 %d）" % (out, n, n_lab, n_tp, n_fp, n_fn, n_silent))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
