# MaaS vs v11 六项对比（机器版）

> 机器 reader/审校，不是人工金标；只能定方向。

## 1. 摘要-only 问答（机器 reader，75题）
- MaaS 43/75，v11 58/75。
- 防硬编题：MaaS 15/15，v11 15/15 明确答无法确认。
- 机器评分记录 answerable 幻觉条数：MaaS 18，v11 15。

## 2. 证据支持率（不是事实正确率）
| 系统 | 严格有支持 | 支持+部分 | 无依据 | 与证据矛盾 |
|---|---:|---:|---:|---:|
| MaaS | 49.4% | 59.5% | 38.0% | 2.5% |
| v11 | 67.0% | 73.4% | 25.0% | 1.6% |

## 3. 时间顺序（仅有 event_timeline 的子集）
- MaaS: Counter({'True': 11, 'False': 3})；v11: Counter({'True': 10, 'False': 4})。
- v11 判为 wrong_order：['b5-16', 'b5-41', 'b3-010', 'i-14a12885']。

## 4. 品牌证据（目标品牌=理想）
- MaaS 分布：{'title_or_metadata_only': 6, 'confirmed_visible': 3, 'suspected': 4, 'not_mentioned': 2}。
- v11 分布：{'title_or_metadata_only': 5, 'confirmed_visible': 3, 'suspected': 7}。
- b5-47：MaaS=confirmed_visible，v11=title_or_metadata_only；人工三级可见度必须确认后再算最终 precision/recall。
- 三级可见度表：brand_visibility_review.csv。

## 5. 内容类型覆盖（描述）
{'video': {'n': 14, 'maas_empty': 1, 'v11_empty': 0}, 'mixed': {'n': 1, 'maas_empty': 0, 'v11_empty': 0}}

## 6. 信息密度（描述，不计总分）
- MaaS: {'time_markers': 20, 'frame_refs': 13, 'uncertainty': 17, 'chars_p50': 907, 'sentences_p50': 12, 'redundancy_p50': 0.7}
- v11: {'time_markers': 116, 'frame_refs': 102, 'uncertainty': 48, 'chars_p50': 1045, 'sentences_p50': 17, 'redundancy_p50': 4.8}
- title-only claims：MaaS 96，v11 72。

## 结论
- 证据支持率方向清楚：v11 更少无依据和矛盾。
- 机器 reader 高 15/75（v11 58 vs MaaS 43），但仍是机器 reader，不能当最终；必须人工 15×5 定调。
- 品牌校准需要人工三级可见度，当前不伪造 precision/recall。
- 15 条只有 video/mixed，没有 article；文章类结论必须等 45 条固定集。
