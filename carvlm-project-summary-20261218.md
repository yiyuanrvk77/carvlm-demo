# carvlm 项目梳理（精简版）

> 日期：2026-12-18
> 目标：提升作品内容分析准确率和违规事实召回，不是提升可处置/不可处置研判。

## 一、核心判断

1. 方向没偏：从只看研判数字，切到逐条对比原 AI 摘要/facts 与 YOLO 新证据。
2. 但还没证明 YOLO 比 Maas 准：Maas 信息更完整，YOLO 目前只是低成本补证。
3. 当前瓶颈不是模型参数，而是输入质量、目标选择和几何证据。
4. 不能放松阈值换召回；误报率上升不可接受。
5. 先做固定样本人工金标，再决定是否扩量。

## 二、已完成

- 四批 653 条已建清单；Maas 已匹配 153 条。
- 第三批 168 条已拉全量帧：143 条有任务，1233 帧，不再封顶 12 帧。
- YOLO 主体帧 + lite 结构化抽取已实现。
- YOLO 检测 bug 已修：负 stride 数组、共用 ONNX session、异常被吞。
- 完成纯 car 策略 30 条同题 A/B。

## 三、关键数据

| 项目 | 结果 |
|---|---|
| 同批 RAG | 3/32、12/36、89/100 |
| 跨批次 RAG | 7/32、12/36、30/100 |
| 第三批跨批次 | 30/100；5/50 组；49/50 挂起 |
| 旧帧数 | 988，每案最多 12 帧 |
| 全量帧 | 143 条任务，1233 帧 |
| 纯 car 30 条 A/B | 22 有效；6 无目标；2 未完成/失败 |
| B 品牌 unknown | 13/22 |
| B 违规 unknown | 10/22 |
| B parking | 8/22 |
| B tokens | 90,882；p50 4,313 |
## 四、关键问题
1. 输入不合格：小红书 403、主页小截图、车机屏回放、无帧。
2. 目标选错：多车场景、标题有理想但实际是问界/比亚迪/荣威。
3. 品牌 unknown 高：30 条中 13/22 读不出。
4. 违规 unknown 高：30 条中 10/22 不敢下事实。
5. 几何关系缺失：能看出停车，但说不出车轮/车身是否压线、跨位。
6. A/B 不公平：Maas 有 17–25 帧 + 标题/OCR/ASR；YOLO 只有 3 帧。

## 五、建议方案
采集准入 → Maas car 主分析 → YOLO 全量帧证据层 → 几何关系 → 证据融合 → 人工复核。

- Maas 负责是什么、发生了什么。
- YOLO 负责目标在哪、证据在哪、几何关系。
- 两边一致才输出；不一致挂起；不拿 YOLO 替代 Maas。

停车几何先做：车位线检测 + Hough + 单应变换俯视图 + 车辆 footprint + 车位多边形求交。
输出 boundary_cross、occupies_two_slots、wheel_line_distance 等数值，不靠 lite 猜。

目标同源：track 连续、取最大/最持久目标、车标 ROI 绑定目标 track、不确定就 unknown。

## 六、评测指标

- 内容分析准确率：人工判正确的事实数 / 输出事实数。
- 违规事实召回：人工标违规中，输出命中行为+帧/时间的比例。
- 误分析率：输出中画面不存在的事实 / 输出事实总数。
- 引用有效率：帧存在、时间对、证据能支撑结论的比例。
- 有效输出率 / 挂起率。
## 七、下一步

1. 冻结纯 car 30 条，人工标主体/违规/场景/误分析/引用。
2. 先用这位大哥停车做车位线+俯视图+footprint 几何验证。
3. 补目标 track 和品牌 ROI 同源校验。
4. 重跑 30 条 B，指标不升就不扩 226。
5. 有效≥24/30、主体≥24/30、违规召回明显提升、误分析不升，再扩量。

## 八、明确不做

- 不批量跑 226/500。
- 不降低阈值凑召回。
- 不把标题关键词当主体。
- 不把聊天/OCR 当画面违规。
- 不用 unknown 冒充提升。

## 九、主要链接

- 纯 car 30 条 A/B：https://zhiruicx.feishu.cn/docx/TyF4diqxmoMqC2xAvYucMvLzn6R
- car 10 条 A/B：https://zhiruicx.feishu.cn/docx/AgNCdL7iWoRauGxjKOvc4Q1Pn4b
- 30 条 Maas vs YOLO：https://zhiruicx.feishu.cn/docx/KgKmdRFRjoNz2bxBZEEcNcrXn1g
- 226 条清单：https://zhiruicx.feishu.cn/docx/IBGSd8SkVoNIjRxHNXVc6IsOnRd
- 653 条清单：https://zhiruicx.feishu.cn/docx/X2oQdO1auoEKVJxNpLOc87FznQd
- GitHub Pages：https://yiyuanrvk77.github.io/carvlm-demo/all-tests.html

> 一句话：Maas 负责分析，YOLO 负责目标与证据；先人工金标 30 条，再谈是否扩量。
