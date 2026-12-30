# -*- coding: utf-8 -*-
"""生成 A2 crop 候选复核页：approve / reject / pending，导出 decisions JSON。

页面把 crop 与带 bbox 的全景缩略图都内嵌为 data URL，不引用本地路径；
决策保存在浏览器 localStorage，点击下载后交给 apply_a2_crop_reviews.py 回写候选 JSON。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import io
import json
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CANDIDATES = os.path.join(HERE, "a2_crop_candidates_20261230.json")
OUT = os.path.join(ROOT, "A2-crop复核-20261230.html")

DECISION_BY_STATUS = {"ready": "approved", "approved": "approved", "rejected": "rejected"}


def candidate_key(item):
    return "%s|%s|%s" % (item.get("case_id"), item.get("frame_index"), item.get("subject_label"))


def decision_for(item):
    review = item.get("review") if isinstance(item.get("review"), dict) else {}
    decision = str(review.get("decision") or "")
    if decision in ("approved", "rejected", "pending"):
        return decision
    return DECISION_BY_STATUS.get(str(item.get("status") or ""), "pending")


def review_note(item):
    review = item.get("review") if isinstance(item.get("review"), dict) else {}
    return str(review.get("note") or "")


def crop_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def data_url(path, max_w=520):
    with Image.open(path) as src:
        im = src.convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, int(im.height * max_w / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def panorama_preview(path, box, max_w=520):
    with Image.open(path) as src:
        im = src.convert("RGB")
    draw = ImageDraw.Draw(im)
    if box and len(box) == 4:
        try:
            x1, y1, x2, y2 = [float(v) for v in box]
            draw.rectangle((x1, y1, x2, y2), outline=(255, 30, 30), width=max(3, int(im.width / 300)))
        except (TypeError, ValueError):
            pass
    if im.width > max_w:
        im = im.resize((max_w, int(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


HEAD = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A2 crop 复核 · 20261230</title>
<style>
body{margin:0;background:#f3f5f8;color:#1c2330;font:14px/1.5 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1280px;margin:0 auto;padding:22px 16px 60px}
h1{font-size:24px;margin:0 0 6px}.lead{color:#536174;margin:0 0 16px}
.bar{position:sticky;top:0;z-index:5;background:#f3f5f8;border-bottom:1px solid #d8dee8;padding:10px 0;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button{border:1px solid #b8c3d4;background:#fff;border-radius:8px;padding:8px 13px;cursor:pointer}
button.primary{background:#1f6feb;color:#fff;border-color:#1f6feb}
button.danger{color:#b42318;border-color:#f0b4ae}
.summary{color:#536174}
.reviewer{display:flex;align-items:center;gap:6px}
.reviewer input{width:150px;border:1px solid #b8c3d4;border-radius:7px;padding:6px 8px;font:inherit}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(390px,1fr));gap:14px;margin-top:16px}
.card{background:#fff;border:1px solid #d8dee8;border-radius:12px;padding:12px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.imgs{display:grid;grid-template-columns:1fr 1fr;gap:8px}
figure{margin:0}figure img{width:100%;border-radius:8px;background:#111;display:block}
.missing{width:100%;min-height:120px;border-radius:8px;background:#e8edf3;color:#68758a;display:flex;align-items:center;justify-content:center}
figcaption{font-size:12px;color:#68758a;margin-top:3px}
.meta{display:flex;flex-direction:column;gap:3px;margin:8px 0;font-size:13px}.meta b{font-size:14px}
.decide{display:flex;gap:14px;margin:8px 0}.decide label{cursor:pointer}
.ok{color:#087443}.no{color:#b42318}
textarea{width:100%;box-sizing:border-box;border:1px solid #d8dee8;border-radius:8px;padding:7px;font:inherit}
</style></head><body><div class="wrap">
<h1>A2 crop 复核 · 20261230</h1>
<p class="lead">本页列出 __TOTAL__ 张待复核候选 crop__EXTRA__。逐张确认是否裁到同一主体且保留车轮接地处/贴邻车位线；状态为 <code>ready</code> 才允许进入 B 臂。候选清单生成时间：<code id="candidatesGeneratedAt">__CANDIDATES_GENERATED_AT__</code>。决策保存在浏览器本地，点击“下载决策 JSON”后运行 <code>python eval/apply_a2_crop_reviews.py 下载文件</code> 回写候选状态。</p>
<div class="bar"><button class="primary" id="download">下载决策 JSON</button><button id="summaryBtn">刷新汇总</button><button class="danger" id="reset">清空本地决策</button><label class="reviewer">复核人 <input id="reviewer" type="text" placeholder="必填" autocomplete="name"></label><span class="summary" id="summary"></span></div>
<div class="grid" id="grid" data-candidates-generated-at="__CANDIDATES_GENERATED_AT__">
"""

CARD = """
<article class="card" data-key="%s" data-crop-sha256="%s">
  <div class="imgs">
    <figure><img src="%s" alt="candidate crop"><figcaption>候选 crop（仅复核，未确认不进 B 臂）</figcaption></figure>
    <figure>%s<figcaption>同帧全景 + bbox（红框）</figcaption></figure>
  </div>
  <div class="meta">
    <b>%s · 帧 %s</b>
    <span>主体：%s</span>
    <span>颜色 / 位置提示：%s / %s</span>
    <span>score：%s · 检测模式：%s</span>
    <span>候选框：%s 个 · 当前状态：<code>%s</code></span>
    <span>版本指纹：<code>%s</code></span>
  </div>
  <div class="decide">
    <label><input type="radio" name="%s" value="pending"%s> 待定</label>
    <label class="ok"><input type="radio" name="%s" value="approved"%s> 通过</label>
    <label class="no"><input type="radio" name="%s" value="rejected"%s> 驳回</label>
  </div>
  <textarea placeholder="复核备注（可选），例如：裁到相邻车 / 遮挡 / 未含车轮接地处" rows="2">%s</textarea>
</article>"""

TAIL = """
</div></div>
<script>
const KEY = "a2_crop_reviews_v1";
const REVIEWER_KEY = "a2_crop_reviewer_v1";
const cards = Array.from(document.querySelectorAll(".card"));
const grid = document.getElementById("grid");
const candidatesGeneratedAt = grid ? (grid.dataset.candidatesGeneratedAt || "") : "";
const reviewerEl = document.getElementById("reviewer");
try { if (reviewerEl) reviewerEl.value = localStorage.getItem(REVIEWER_KEY) || ""; } catch (e) {}
const defaults = {};
for (const c of cards) {
  const checked = c.querySelector("input[type=radio]:checked") || c.querySelector("input[type=radio]");
  defaults[c.dataset.key] = { decision: checked ? checked.value : "pending", note: c.querySelector("textarea").value || "", crop_sha256: c.dataset.cropSha256 || "" };
}
function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "{}");
    return raw && typeof raw === "object" ? raw : {};
  } catch (e) {
    return {};
  }
}
function save(d) {
  try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {}
}
function current() {
  const d = {};
  for (const c of cards) {
    const r = c.querySelector("input[type=radio]:checked");
    const t = c.querySelector("textarea");
    d[c.dataset.key] = { decision: r ? r.value : "pending", note: t ? t.value : "", crop_sha256: c.dataset.cropSha256 || "" };
  }
  return d;
}
function counts(d) {
  const n = { pending: 0, approved: 0, rejected: 0 };
  for (const k of Object.keys(d)) {
    const dec = d[k] && d[k].decision ? d[k].decision : "pending";
    if (n[dec] === undefined) n[dec] = 0;
    n[dec] += 1;
  }
  return n;
}
function updateSummary() {
  const n = counts(current());
  const el = document.getElementById("summary");
  if (el) el.textContent = "共 " + cards.length + " 张：通过 " + n.approved + " / 驳回 " + n.rejected + " / 待定 " + n.pending;
}
function applyState(state) {
  for (const c of cards) {
    const x = state[c.dataset.key] || defaults[c.dataset.key];
    const dec = x && x.decision ? x.decision : "pending";
    const radios = c.querySelectorAll("input[type=radio]");
    for (const r of radios) { r.checked = r.value === dec; }
    const t = c.querySelector("textarea");
    if (t) t.value = x && typeof x.note === "string" ? x.note : "";
  }
  updateSummary();
}
function persistCurrent() { save(current()); updateSummary(); }
for (const c of cards) {
  c.querySelectorAll("input[type=radio]").forEach(function (r) { r.addEventListener("change", persistCurrent); });
  c.querySelector("textarea").addEventListener("input", persistCurrent);
}
if (reviewerEl) reviewerEl.addEventListener("input", function () { try { localStorage.setItem(REVIEWER_KEY, reviewerEl.value); } catch (e) {} });
document.getElementById("summaryBtn").onclick = updateSummary;
document.getElementById("reset").onclick = function () {
  if (confirm("清空浏览器里的复核决策并恢复为已回写状态？")) { localStorage.removeItem(KEY); applyState({}); }
};
document.getElementById("download").onclick = function () {
  const reviewer = reviewerEl ? reviewerEl.value.trim() : "";
  if (!reviewer) { alert("请先填写复核人"); return; }
  if (!candidatesGeneratedAt) { alert("候选清单缺少生成时间，请重新生成复核页"); return; }
  const decisions = current();
  const n = counts(decisions);
  const payload = { schema_version: 2, generated_at: new Date().toISOString(), reviewer: reviewer, candidates_generated_at: candidatesGeneratedAt, candidate_count: cards.length, counts: n, decisions: decisions };
  const blob = new Blob([JSON.stringify(payload, null, 1)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "a2_crop_decisions.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
};
applyState(load());
</script></body></html>"""


def render_card(item, index, root=ROOT):
    key = candidate_key(item)
    crop_path = os.path.join(root, item.get("crop_path") or "")
    pano_rel = item.get("panorama_path") or ""
    pano_path = os.path.join(root, pano_rel) if pano_rel else ""
    crop_src = data_url(crop_path)
    sha = crop_sha256(crop_path)
    sha_short = sha[:12] + "…"
    pano_src = panorama_preview(pano_path, item.get("selected_box")) if pano_path and os.path.isfile(pano_path) else ""
    pano_html = """<img src="__SRC__" alt="panorama">""".replace("__SRC__", pano_src) if pano_src else """<div class="missing">全景不可用</div>"""
    meta = item.get("detector_meta") if isinstance(item.get("detector_meta"), dict) else {}
    hints = item.get("hints") if isinstance(item.get("hints"), dict) else {}
    top = item.get("top_candidates") if isinstance(item.get("top_candidates"), list) else []
    decision = decision_for(item)
    radio_name = "decision-%d" % index
    checked = {"pending": "", "approved": "", "rejected": ""}
    checked[decision] = " checked"
    return CARD % (
        html.escape(key, quote=True),
        sha,
        crop_src,
        pano_html,
        html.escape(str(item.get("case_id"))),
        html.escape(str(item.get("frame_index"))),
        html.escape(str(item.get("subject_label"))),
        html.escape(str(hints.get("color") or "-")),
        html.escape(str(hints.get("position") or "-")),
        html.escape(str(item.get("selected_score") if item.get("selected_score") is not None else "-")),
        html.escape(str(meta.get("mode") or "-")),
        len(top),
        html.escape(str(item.get("status") or "-")),
        sha_short,
        radio_name, checked["pending"],
        radio_name, checked["approved"],
        radio_name, checked["rejected"],
        html.escape(review_note(item)),
    )


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default=CANDIDATES)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    with open(args.candidates, encoding="utf-8-sig") as f:
        data = json.load(f)
    raw_crops = list((data.get("crops") or {}).values()) if isinstance(data.get("crops"), dict) else []
    crops = []
    for item in raw_crops:
        cp = item.get("crop_path")
        if not cp:
            continue
        full = os.path.join(ROOT, cp)
        if os.path.isfile(full):
            crops.append(item)
    cards = [render_card(item, idx, ROOT) for idx, item in enumerate(crops)]
    extra = ("；另有 %d 张缺图未列出" % (len(raw_crops) - len(crops))) if len(raw_crops) > len(crops) else ""
    generated_at = data.get("generated_at") if isinstance(data.get("generated_at"), str) else ""
    head = HEAD.replace("__TOTAL__", str(len(cards))).replace("__EXTRA__", extra).replace("__CANDIDATES_GENERATED_AT__", html.escape(generated_at, quote=True))
    html_text = head + "\n".join(cards) + TAIL
    out_path = os.path.abspath(args.out)
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_text)
    print("wrote %s (%d cards%s)" % (out_path, len(cards), extra))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
