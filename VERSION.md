# carvlm 版本快照 v0.1-20261217

> 本版本为当前本地测试与 demo 快照，不是生产上线版本。
> 版本号：`v0.1-20261217`  
> 对应 Git commit：以本文件提交后的 `carvlm-demo` 仓库 commit 为准。

## 一、当前策略口径

- 策略架构：`carvlm strategy v2`
- 判定口径：`policy v21`
- 主链路：确定性规则 → 全量 RAG（固定 4 参考）兜底 → 证据不足挂起
- embedding / kNN：只选参考案例，不直接出结论
- RAG-lite：仅影子实验，不进主链路
- 官方媒体门：建联媒体 → 官方媒体校验 → 内容判定
- 图谱：只管词/梗/黑称，不做判定
- 图片来源：图文帖走 `image_recognition`，视频走 `frames_source` 取帧
- 声纹：仅指定人物二值确认 / BGM 辅助，不单独定性

## 二、当前测试结论

### 三批 168 条

- 总案例 168；MaaS 匹配 143；详情帧 988；KG 命中 142
- 第三批同批 RAG：89/100，39/50 pair，负样本 0 过判
- 第三批跨批次 RAG：30/100，5/50 pair，49/50 挂起
- 结论：89 是库内上限，30 是生产下限；上线门按跨批次

### 证据召回

- 全量帧 701；有帧 78/100；>12 帧 28 条；三批 55/143 任务 >12 帧
- 主体召回 54/79；违规召回 17/27
- 选择性证据抽取：触发 30/100；主体 54/79→70/79；违规 17/27→22/27；24,959 tokens；citation 9/30
- 结论：证据抽取有候选增益，但 citation 不足，不能直接上线

### YOLO v10 原型

- YOLO 1fps + track + 目标框 + 3 帧 + 时间候选 + 缺失证据门
- 6 条视频：5 次模型调用，21,647 tokens，约 4.3k/次，2.6–4.2s
- 结果：c7 blocked_road；c8 unknown；c51 unknown（目标太小跳过）；c52 lane_change；c55 blocked_road；c56 unknown
- 结论：事实层可用性提升，但仍需人工/政策层判定，不进生产主链路

## 三、已知限制

- 跨批次回归集尚未冻结
- 100 条证据人工标签尚未完成
- `citation_valid` 目前只代表时间/证据类型/缺失门通过，不是逐字引用
- YOLO track 仍会断/串，ReID 未正式接入
- 图片库自动比对未开；声纹库尚未做业务验证
- JEPA / 本地分类器蒸馏不做

## 四、线上入口

- 主 demo：https://yiyuanrvk77.github.io/carvlm-demo/
- 三批真实测试：https://yiyuanrvk77.github.io/carvlm-demo/all-tests.html
- 证据召回：https://yiyuanrvk77.github.io/carvlm-demo/evidence-recall.html
- 接口边界：https://yiyuanrvk77.github.io/carvlm-demo/interfaces.html
- 流程图：https://github.com/yiyuanrvk77/carvlm-demo/blob/main/carvlm策略流程图.png
- 详细报告：https://github.com/yiyuanrvk77/carvlm-demo/blob/main/三批168条-测试案例与结果-详尽版.md

## 五、版本管理约定

- 每次策略/评测口径变化，先提交 Git commit，再打 tag
- tag 格式：`v0.1-YYYYMMDD` / `v0.2-YYYYMMDD`
- 已冻结快照不覆盖，只新增 tag
- 当前 tag：`v0.1-20261217`
