# -*- coding: utf-8 -*-
"""由 _cases_v2_149.json 生成审查页 cases-v2-149.html。"""
from __future__ import annotations

import html, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = """*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#1d2129;font:14px/1.7 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1500px;margin:0 auto;padding:22px 18px 60px}h1{font-size:26px;margin:0 0 4px}
.lead{color:#4e5969;margin:0 0 12px}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0 16px}
.stat{background:#fff;border:1px solid #e3e8f0;border-radius:10px;padding:10px 12px}.stat .k{color:#6b7280;font-size:13px}
.stat .v{font-size:22px;font-weight:700}.stat .v small{font-size:12px;color:#6b7280;font-weight:400}
.case{background:#fff;border:1px solid #e3e8f0;border-radius:10px;padding:10px 12px;margin-bottom:10px}
.h{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.pill{background:#f2f6ff;border:1px solid #d6e2ff;border-radius:999px;padding:1px 9px;font-size:12px;color:#165dff}
.pill.ok{background:#f0fbf4;border-color:#b7e3c7;color:#237804}.pill.warn{background:#fff7e6;border-color:#ffd591;color:#8a4b00}
.chip{display:inline-block;background:#f7f9fc;border:1px solid #e3e8f0;border-radius:6px;padding:2px 7px;margin:2px 4px 2px 0;font-size:12px}
.chip.pri{background:#eef5ff;border-color:#9bbcff;font-weight:700}.chip em{color:#0958d9;font-style:normal}
table{border-collapse:collapse;width:100%;margin-top:6px;font-size:12.5px}
th,td{border:1px solid #e8ecf3;padding:3px 6px;text-align:left;vertical-align:top}
th{background:#fafbfd;color:#4e5969}.bad{color:#cf1322;font-weight:700}.q{color:#4e5969}
.filter{margin:8px 0 14px;display:flex;gap:8px;flex-wrap:wrap}
.filter input,.filter select{padding:6px 9px;border:1px solid #d5dce8;border-radius:6px;font-size:13px}"""


def esc(v):
    return html.escape(str(v if v is not None else ""))


def main():
    data = json.load(open(os.path.join(ROOT, "_cases_v2_149.json"), encoding="utf-8"))
    stat = data["stat"]
    blocks = []
    for c in data["cases"]:
        cars = [s for s in c["subjects"] if s["entity_type"] == "目标车"]
        ppl = [s for s in c["subjects"] if s["entity_type"] == "人物"]
        others = [s for s in c["subjects"] if s["entity_type"] not in ("目标车", "人物")]
        chips = " ".join(
            '<span class="chip%s">%s · %s · %s%s%s%s</span>' % (
                " pri" if s["is_primary"] else "", esc(s["subject_id"]), esc(s["entity_type"]),
                esc(s["brand"] or "—"), (" " + esc(s["series"])) if s.get("series") else "",
                (" <em>" + esc(s["brand_evidence"]) + "</em>") if s["brand_evidence"] != "none" else "",
                " ★" if s["is_primary"] else "")
            for s in c["subjects"])
        mapped = sum(1 for e in c["events"] if e.get("subject_id"))
        rows = "".join(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class=\"q\">%s</td></tr>" % (
                esc(e["event_id"]),
                esc(e["subject_id"]) if e.get("subject_id") else '<span class="bad">未绑定</span>',
                esc(e["action"]), esc(",".join(str(x) for x in (e["time"].get("frame_index") or []))),
                esc((e["evidence"].get("quote") or "")[:60]))
            for e in c["events"])
        table = ("<table><thead><tr><th>事件</th><th>主体</th><th>类型</th><th>帧</th><th>引用</th></tr></thead><tbody>"
                 + rows + "</tbody></table>") if c["events"] else ""
        pills = ['<span class="pill">车 %d</span>' % len(cars), '<span class="pill">人 %d</span>' % len(ppl)]
        if others:
            pills.append('<span class="pill">其他 %d</span>' % len(others))
        cls = "ok" if (c["events"] and mapped == len(c["events"])) else "warn"
        pills.append('<span class="pill %s">事件 %d/%d 已绑定</span>' % (cls, mapped, len(c["events"])))
        blocks.append(
            '<section class="case"><div class="h"><b>%s</b>%s<a href="%s" target="_blank">原帖</a></div>'
            '<div class="subj">%s</div>%s</section>' % (
                esc(c["case_id"]), "".join(pills), esc(c["source"]), chips, table))
    n = max(1, stat["cases"])
    bind = 100.0 * stat["events_mapped"] / max(1, stat["events_total"])
    stats = "".join([
        '<div class="stat"><div class="k">映射成功</div><div class="v">%d<small> / %d</small></div></div>' % (stat["cases"], stat["cases"]),
        '<div class="stat"><div class="k">多车同框</div><div class="v">%d<small> / %d</small></div></div>' % (stat["multi_car"], stat["cases"]),
        '<div class="stat"><div class="k">主体总数</div><div class="v">%d</div></div>' % stat["subjects_total"],
        '<div class="stat"><div class="k">主要主体唯一</div><div class="v">%d<small> / %d</small></div></div>' % (stat["primary_ok"], stat["cases"]),
        '<div class="stat"><div class="k">事件绑定率</div><div class="v">%.1f%%<small> %d/%d</small></div></div>' % (bind, stat["events_mapped"], stat["events_total"]),
        '<div class="stat"><div class="k">全部事件可绑定</div><div class="v">%d<small> / %d</small></div></div>' % (stat["all_events_mapped"], stat["has_event"]),
    ])
    page = "".join([
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        '<title>事件级 schema v2 · 149 条落地</title><style>', CSS, "</style></head><body><div class=\"wrap\">",
        "<h1>事件级 schema v2 · 一条内容 → N 个主体（149 条全量）</h1>",
        '<p class="lead">由 MaaS <code>analysis</code>（entities / violations / scenes）映射而来。每案恰好 1 个主要主体（★）；每条违规事件尽量绑定到 <code>subject_id</code>，绑不上就明写「未绑定」，不硬凑。</p>',
        '<div class="stats">', stats, "</div>",
        '<div class="filter"><input id="q" placeholder="搜 case id / 品牌 / 引用"><select id="f"><option value="all">全部</option><option value="multi">多车同框</option><option value="unbound">有未绑定事件</option></select><span id="cnt" style="color:#6b7280"></span></div>',
        "".join(blocks),
        """</div><script>
const cases=[...document.querySelectorAll('.case')];
function apply(){const q=document.getElementById('q').value.trim();const f=document.getElementById('f').value;let n=0;
cases.forEach(c=>{const t=c.innerText;let ok=true;if(q&&!t.includes(q))ok=false;
if(f==='multi'&&!/车 ([2-9]|\\d\\d)/.test(t))ok=false;
if(f==='unbound'&&!t.includes('未绑定'))ok=false;
c.style.display=ok?'':'none';if(ok)n++;});
document.getElementById('cnt').textContent='显示 '+n+' / '+cases.length;}
document.getElementById('q').oninput=apply;document.getElementById('f').onchange=apply;apply();
</script></body></html>"""])
    out = os.path.join(ROOT, "cases-v2-149.html")
    open(out, "w", encoding="utf-8").write(page)
    print("written", out, len(page), "bytes; cases", stat["cases"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
