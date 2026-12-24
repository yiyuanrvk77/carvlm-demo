# -*- coding: utf-8 -*-
import io
p = "eval/recompute_pr.py"
s = io.open(p, encoding="utf-8").read()
if "no_visual_ids" not in s:
    s = s.replace('def compute(gold_map=None):',
                  'def no_visual_ids():\n'
                  '    """从 _media_audit_37.json 读「没有可用画面」的样本（纯文字帖/占位封面）。"""\n'
                  '    p = os.path.join(ROOT, "_media_audit_37.json")\n'
                  '    if not os.path.exists(p):\n'
                  '        return set()\n'
                  '    rows = json.load(io.open(p, encoding="utf-8"))\n'
                  '    return {x["id"] for x in rows if x.get("visual") is False}\n'
                  '\n\n'
                  'def compute(gold_map=None, exclude_no_visual=False):', 1)
    s = s.replace('    tp = fp = fn = tn = 0\n    sens_tp = sens_fn = 0',
                  '    skip = no_visual_ids() if exclude_no_visual else set()\n'
                  '    tp = fp = fn = tn = 0\n    sens_tp = sens_fn = 0', 1)
    s = s.replace('        if out == "未计入P/R":\n            continue',
                  '        if out == "未计入P/R":\n            continue\n'
                  '        if cid in skip:\n            continue', 1)
    s = s.replace('    new = compute({k: (v.get("人工行为类型") or "").strip() for k, v in merged.items()})',
                  '    new = compute({k: (v.get("人工行为类型") or "").strip() for k, v in merged.items()})\n'
                  '    new_nv = compute({k: (v.get("人工行为类型") or "").strip() for k, v in merged.items()},\n'
                  '                     exclude_no_visual=True)', 1)
    s = s.replace('    print("复核之后", {k: new[k] for k in keys})',
                  '    print("复核之后", {k: new[k] for k in keys})\n'
                  '    print("剔除无可用画面后", {k: new_nv[k] for k in keys})', 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched")
else:
    print("already")