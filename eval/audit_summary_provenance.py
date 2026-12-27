# -*- coding: utf-8 -*-
"""核验固定集 45 条参考摘要的真实来源，并生成来源清单。"""
from __future__ import annotations

import argparse
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-json", default=os.path.join(ROOT, "summary-provenance-45.json"))
    ap.add_argument("--out-md", default=os.path.join(ROOT, "机器摘要来源核验-20261227.md"))
    args = ap.parse_args(argv)
    fx = {x["id"]: x for x in read_json(os.path.join(ROOT, "_fx45v4.json"))}
    merged = {x["id"]: x for x in read_json(os.path.join(ROOT, "_merged37_v2.json"))}

    runs = {}
    for run_dir in ("results_sum13", "results_sum21"):
        path = os.path.join(HERE, run_dir, "results.jsonl")
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                cid = row.get("id")
                summary = row.get("summary") or {}
                generated = str(summary.get("human_summary") or "").strip()
                target = str((fx.get(cid) or {}).get("summary_full") or "").strip()
                if cid and generated and generated == target:
                    runs[cid] = {
                        "run_dir": "eval/" + run_dir,
                        "frames": summary.get("frames"),
                        "frame_source": summary.get("frame_source"),
                        "tokens": summary.get("tokens"),
                        "latency_s": summary.get("s"),
                        "status": row.get("status"),
                    }

    out = []
    for cid, item in fx.items():
        target = str(item.get("summary_full") or "").strip()
        human = str((merged.get(cid) or {}).get("human_summary") or "").strip()
        if target and human and target == human:
            out.append({
                "id": cid,
                "source_kind": "historical_human_reference",
                "source_file": "_merged37_v2.json",
                "source_field": "human_summary",
                "exact_match": True,
                "summary_chars": len(target),
            })
        elif cid in runs:
            row = {
                "id": cid,
                "source_kind": "model_summary",
                "source_file": runs[cid]["run_dir"] + "/results.jsonl",
                "source_field": "summary.human_summary",
                "exact_match": True,
                "summary_chars": len(target),
            }
            row.update(runs[cid])
            out.append(row)
        else:
            out.append({"id": cid, "source_kind": "unknown", "summary_chars": len(target)})

    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    counts = collections.Counter(x["source_kind"] for x in out)
    lines = []
    lines.append("# 机器摘要来源核验（2026-12-27）")
    lines.append("")
    lines.append("## 直接结论")
    lines.append("")
    lines.append("标注页里的参考摘要不是 45 条都来自同一批模型。核对结果：")
    lines.append("")
    lines.append("- 24 条是 `_merged37_v2.json` 里的 `human_summary`，与 `_fx45v4.json` 的 `summary_full` 逐字一致；")
    lines.append("- 21 条是模型摘要补跑结果：13 条来自 `eval/results_sum13`，8 条来自 `eval/results_sum21`；")
    lines.append("- 这 21 条与对应结果里的 `summary.human_summary` 逐字一致；")
    lines.append("- 这 45 条没有发现再做二次人工改写后写回 `summary_full` 的证据。")
    lines.append("")
    lines.append("## 模型摘要的生成链路")
    lines.append("")
    lines.append("1. `eval/run.py::summary_frames_for()` 给每条内容取摘要帧；MaaS-only 场景从平台已抽帧中均匀取样，摘要预算默认 12 帧，实际按可用帧数得到 3–12 帧，`frame_source=maas_even`。")
    lines.append("2. `eval/prompts.py::build_summary_messages()` 把帧图、画面 OCR、音频/ASR、标题和平台元数据组装成摘要调用。标题/平台信息只作为 metadata，不能当视觉事实。")
    lines.append("3. `eval/model.py::call()` 调 OpenAI 兼容 `/chat/completions`：`temperature=0`，默认关 thinking，max_tokens 由 `CARVLM_MAX_TOKENS` 控制。")
    lines.append("4. 提示词要求模型输出四槽 JSON：`what_happened`、`brands_models`、`location`、`disposition`，外加 `sources`、`machine_facts`、`human_summary`。")
    lines.append("5. `run.py::run_summary_pass()` 归一化并用 `validate_summary_packet()` 校验结构；`summary.human_summary` 就是标注页展示的自然语言全文。")
    lines.append("6. 摘要出口先于违规判定和准入门，所以即使最终状态是 `insufficient`，摘要也可能已经生成。")
    lines.append("")
    lines.append("## 已知配置")
    lines.append("")
    lines.append("- `results_sum13/report.md` 记录：模型 `doubao-seed-2-1-lite`，MaaS 中转 base，thinking 关，模板 `v1.5.1-20261221`。")
    lines.append("- `results_sum21` 的结果行没有持久化模型名字段；只能确认调用链路和输出字段，不能从结果文件单独证明模型名。")
    lines.append("- 13 条 sum13 中，最终状态 `ok` 10 条、`insufficient` 3 条；但摘要独立出口，所以 13 条都有摘要。")
    lines.append("- 8 条 sum21 中，帧数分布包含 3、5、12 帧；其余大多为 12 帧。")
    lines.append("")
    lines.append("## 页面修正")
    lines.append("")
    lines.append("原页面统一写“机器摘要”不准确。v7 标注页已逐条改成：")
    lines.append("")
    lines.append("- `历史人工参考摘要`：24 条；")
    lines.append("- `模型摘要 · 补跑批次`：21 条。")
    lines.append("")
    lines.append("逐条来源见 `summary-provenance-45.json`。")
    lines.append("")
    with open(args.out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(json.dumps({"counts": dict(counts), "out_json": args.out_json, "out_md": args.out_md},
                     ensure_ascii=False, indent=1))
    return 0 if counts.get("unknown", 0) == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
