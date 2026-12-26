# 本地评测（eval）

把"表现不好"的样本拉到本地，用新提示词重跑一遍，只看两件事：**token 用量**和**整体耗时**。
不动线上 MaaS 策略，不写平台库。

## 一条命令

```bash
# 1) 只做泄露审计（不需要视频、不需要 key）
python eval/run.py --audit

# 2) 离线演练：合成 30s 视频，跑通抽帧 + 指标（token 是假的）
python eval/run.py --mock --synthetic 30 --limit 3 --dump-prompts

# 3) 真实跑
set ARK_API_KEY=sk-...
python eval/run.py --limit 8 --dump-prompts
```

Windows 上把 `python` 换成装了依赖的解释器；ffmpeg 用 `FFMPEG` 环境变量指定，或 `pip install imageio-ffmpeg`。

## 泄露审计（重点）

**判定**：提示词与测试集字段归一化后求最长公共子串。

| 情况 | 处理 |
|---|---|
| ≥10 字重合 | 阻断 |
| 短文本被整句抄（占比 ≥80% 且 ≥6 字） | 阻断 |
| 出现 UUID / 任务 ID | 阻断 |
| 8–9 字重合 | 警告，人工看一眼 |

**禁入字段**：标题、采集/AI 摘要、子类型、人工复核、期望结论。
**允许输入**：帧图、帧时间点、画面 OCR（来自像素，不是人工标注）。

短文本那条规则是必须的：像"很灵性"这种 3 字标题，10 字阈值永远抓不到，但它被整句抄进提示词就是 100% 泄露。

审计不通过时 `run.py` 直接退出（返回码 2），**不会**带着泄露跑模型。

每次跑批都会产出 `results/leak-report.md`；`--dump-prompts` 会把实际提示词落盘到 `results/prompts/`，可以直接抽样核对。

## 指标口径

- **耗时**：探帧 + 抽帧 + 模型，不含下载（下载单列）。30s 常规、90s 极限，超 90s 直接标 `too_long` 不跑。
- **token**：取接口返回的 `usage`，同时记录 prompt / completion 分项。
- 帧预算：≤35s 取 8 帧，≤60s 取 10 帧，≤90s 取 12 帧。

## 目录

| 文件 | 作用 |
|---|---|
| `cases.json` | 用例清单（禁入字段都标了） |
| `build_cases.py` | 从 car30 + 226 清单生成 cases.json，选择规则可复现 |
| `leakcheck.py` | 泄露审计 |
| `prompts.py` | 静态提示词模板（版本 + 指纹） |
| `frames.py` | 1fps 粗抽 → 运动峰值 → 高清重抽 |
| `fetch.py` | 抖音（分享页取无水印地址，免 cookie）/ 直链 / MaaS 帧 / yt-dlp |
| `model.py` | OpenAI 兼容调用 + mock |
| `run.py` | 入口：审计 → 抽帧 → 模型 → 报告 |
| `tests/` | 16 条单测，含"泄露必须被拦下"的闸门测试 |

## 当前状态

- 用例：22 条（30 条纯 car 中，无效 8 条 / 品牌 unknown 21 条 / 违规 unknown 18 条，去重后 22 条有原始链接）
- 泄露审计：22 条全部通过，模板级通过；1 条因画面字幕含标题而告警（OCR 来自像素，不算注入）
- 真实跑：已跑通 3 组（MaaS 帧 20/22、真实视频 15/22），见 `results/`
- 单条实测：30s 视频 13.2s / 11.6k tokens；60–75s 视频 18.9s / 14.7k tokens，全部 ≤30s
- 拿不到视频的：小红书图文 4 条、抖音图文 1 条（平台不存视频，只存帧）
- >90s 的 2 条按策略跳过

## 两遍式抽帧 + 主体打分（2026-12-20 新增）

```bash
# 先切事件窗，再对窗 3fps 细看；同时按 track 打分选主体
python eval/run.py --cases eval/cases.json --frames-source video \
  --two-pass --two-pass-windows 3 --fine-fps 3 --subject-score \
  --out eval/results/twopass
```

- `twopass.py`：6fps 灰度扫 → 帧差+直方图切窗 → 每窗 3fps×6 帧 → 窗外补 2 帧锚点；
- `subject.py`：track 只做候选，主体按 `0.4×时长 + 0.3×面积 + 0.3×标题相似度` 打分，其余车生成“忽略”提示；
- 覆盖率对照：`python eval/bench_twopass.py`（30s 视频、1.2s 事件：1fps 3/5 → 两遍式 5/5）；
- 长尾集：`python eval/longtail.py` → `longtail-set.json`；`python eval/collect_longtail.py` 只下载抖音直链。

注意：两遍式只对 `--frames-source video` 生效；MaaS 只有 3–17 帧，没有按时间重新抽帧的接口。
## 固定验收集与证据契约（2026-12-26 新增）

### 固定集 P0

- `eval/fixed_cases_45.json`：45 条固定集 case/task 清单。
- `eval/eval_suite.py`：标注校验、冻结、三跑多数票聚合、分层评分。
- `eval/P0-验收操作手册.md`：从导出标注到出分的完整步骤。
- `carvlm-人工标注-45条-20261226.xlsx`：45 条带缩略图/下拉框的人工标注表，`eval/import_label_workbook.py` 可转回 `label-45.json`。
- 当前 `label-45.json` 和 `eval/fixed_eval_set_v1.json` 尚未生成，`ready` 会失败，这是预期门禁。

```powershell
python eval/eval_suite.py validate --labels label-45.json --strict
python eval/eval_suite.py freeze --labels label-45.json
python eval/eval_suite.py ready
python eval/eval_suite.py score --labels label-45.json --pred <results_dir> --require-runs 3
```

### 证据契约

- `eval/evidence_contract.py`：结论必须带帧；几何类必须有 wheel/line/side/frame；不满足时 `auto_disposition_allowed=false` 并进复核，不把“没证据的自信结论”送自动处置。
- `eval/geometry_engine.py`：纯 Python 停车几何计算，接受后续 detector/SAM2 adapter 输出的 mask、车位 polygon 和轮位点。
- `eval/frame_policy.py`：按停车几何、动态事件、常规场景分配帧，不全局加帧。
- `eval/build_hard_negative_manifest.py`：汇总现有 38 条负例候选。

```powershell
python eval/test_eval_suite.py
python eval/build_hard_negative_manifest.py
```

`run.py` 已接入证据契约：每条结果新增 `evidence_contract` 和 `auto_disposition_allowed`，原先的 `violation_types` 仍保留，方便把“发现”与“自动处置”分开评估。
