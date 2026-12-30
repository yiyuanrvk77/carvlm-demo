# 摘要等价性 pilot（15×5）

## 当前文件

- `summary-equivalence-gold.html`（源文件：`eval/summary_equivalence_pilot/gold-review.html`）：视频组工作台。必须打开 MaaS 任务看视频，核对并修改机器草案。
- `summary-equivalence-summary.html`（源文件：`eval/summary_equivalence_pilot/summary-only.html`）：摘要组工作台。只能看 v11 摘要。当前题目仍是机器草案，正式盲测前应由 gold review 生成最终题面。
- `summary-equivalence-video.html`（源文件：`eval/summary_equivalence_pilot/video-only.html`）：视频组答题页。只看视频，不看摘要。
- `questions_draft.json` / `questions_15x5.csv`：75 个机器候选问题和答案草稿，不是人工金标。
- `score_pilot.py`：读取三份导出 JSON，做 LLM 预评分并输出待人工复核的 CSV。
- `union_coverage.py` / `union_adjudication.csv` / `union_summary.json`：两臂题面并集 + 人工裁口径。必含事实覆盖原先是 v11 自己 event pack 出题、再给 MaaS 打分（自证），一律不能当结论；在 CSV 里给 `keep_human` 填 1/0 后重跑脚本，得到人工题面下的两臂覆盖率。
- `brand_trace_audit.py` / `brand_trace_audit.csv` / `brand_trace_audit.json`：摘要里点名的品牌逐个核对“有没有帧级视觉/OCR 事实”。没有帧级依据的品牌按规则只能写外观、不点名；`evidence` 空串要显示“平台未提供逐条依据”，不能显示“未提供可见依据”。
- 版本：v2.1 = v2.0 契约 + 必含清单 + 疑似品牌状态 + 时间锚点转帧引用（`--v21`）；15 条 smoke 当前 15/15 过质检。公平评测用 `--no-maas-summary`（提示词里不带 MaaS 摘要）；审计见 `提示词泄露审计-20261230.md`，性能见 `提示词与性能实测-20261230.md`。
- 根治层：`eval/claim_ledger.py`（证据→主张：来源类型/主体/绑定证据/冲突）+ `eval/claim_gate.py`（契约校验与确定性修补：平台线索必须归因、多主体冲突必须弃权、否定式结论禁止）；已接入 `summary_postprocess` 与 `validate_v11_text`。
- 生成侧：`eval/summary_postprocess.py`（无帧级依据品牌降级、路名按 OCR 收窄、ASR 补采、越界引用清理、句末闭合）；`eval/refresh_summaries_v11.py` 已接入；`eval/rerun_summaries_v19.py` 复用已存证据只重跑提示词；选帧侧 `dedupe_same_time` 去掉同时间戳重复帧。
- 回收侧：`eval/summary_equivalence_pilot/score_ab_review.py`（ab_review.json → A/B 胜负表）；`eval/lock_fixed_45.py`（45 条固定集指纹与类型配比锁定）。
- 标注入口：仓库根目录 `review-index.html`（四件事；`打开标注页.bat` 双击打开）、`review-ab.html`（A/B 摘要标注：帧图 + OCR/违规/ASR + A=MaaS / B=v1.8 或 v1.9 切换，两版分别判，导出含 `b_version` 的 `ab_review.json`；生成脚本 `build_ab_page.py` + `review_ab_template.html`）、`review-union.html`（并集裁表，导出 `union_adjudication_filled.csv`）、`review-brand.html`（品牌复核，导出 `brand_visibility_filled.csv` / `brand_rule_decisions.csv`）；生成脚本 `build_review_pages.py` + `review_*_template.html`。

## 步骤

1. 视频组打开 `gold-review.html`，逐条看视频核对 5 个问题，勾选“已看视频并核对”，导出 `gold_review.json`。
2. 把 `gold_review.json` 回传后，用确认后的题面重新生成 `summary-only.html` / `video-only.html`。
3. 摘要组只打开摘要页答题；视频组只打开视频页答题；两边不互看。
4. 导出 `summary_answers.json` / `video_answers.json`，运行 `score_pilot.py` 预评分。
5. 人工复核 `score_review.csv` 的 `human_*` 列，以人工分为准。

## 标注回收后（脚本已就绪）

- 并集：`review-union.html` 导出 `union_adjudication_filled.csv` → 覆盖 `union_adjudication.csv` → `python eval/summary_equivalence_pilot/union_coverage.py`（`keep_human` 会被保留，输出人工题面口径）。
- 品牌三级可见度：`review-brand.html` 导出 `brand_visibility_filled.csv` → `python eval/summary_equivalence_pilot/score_brand_visibility.py --filled <csv>`，按“仅清晰”和“清晰+部分”两套口径各出 precision/recall，不合成单一数字。
- 品牌处置：`brand_rule_decisions.csv`（保留 / 只写外观 / 注明来源）→ 按决定改对应摘要，其中 b5-49 的奔驰/本田冲突单独记。
- 15×5：`gold_review.json` → `python eval/summary_equivalence_pilot/ingest_gold_review.py --gold <json> --publish`，只应用 `verified=yes` 的题，重建并发布 `summary-equivalence-summary.html` / `summary-equivalence-video.html`。

## 当前只是方法 pilot

机器候选题和机器评分都只是代理；只有视频组核对后的金标和人工评分才能支持“读摘要≈看视频”的结论。


## Protocol v2

- Each video has 4 answerable questions plus 1 video-unanswerable question, used to detect hard-coding.
- Video group is a fixed human baseline (same person, one full viewing), not ground truth.
- Evidence-support rate is not factual accuracy; contradiction is a separate severe category.
- Brand calibration uses clear/partial/invisible logo visibility and reports precision/recall separately.
