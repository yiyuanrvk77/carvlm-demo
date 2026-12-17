# carvlm 接口接入说明（2026-12-17）

## 一、图文识别

- 平台统一 API：https://maas.zhiruicx.com/api/v1/...
- 任务提交开启：services.image_recognition = {enabled:true, scope:{max_images:20}}
- 默认关闭；max_images 只能 1~50，超了 400。
- 结果：GET /api/v1/tasks/{task_id}/image-recognition
- 跨任务：GET /api/v1/image-recognition/results?task_id=... / news_uuid=... / content_hash=...
- 返回：每张图画面描述、OCR 文字、原图链接；读取不额外扣费。
- 参考图库：GET/POST /api/v1/image-recognition/entries；需要 image_editor；图片链接 1 小时有效。
- 边界：一期只做图文帖内嵌图；视频不抽帧、不识别；参考图库只能建档，自动比对未开。

## 二、声纹库

- 网关：/api/v1/voiceprint/*
- 能力：列表/详情、建档、改信息/归档、原音频试听链接（1 小时）、识别留痕、人工复核、库计数。
- 识别服务：/speaker/embed、/bgm/analyze，仅服务间调用。
- 任务提交：voiceprint = {enabled:true, scope:{speaker_ids:[], bgm_ids:[]}}
- 默认关闭；scope 必填，空的 400；人物最多 20 个。
- 边界：人物声纹只做指定人物二值确认，不做全网认人；音频段至少 3 秒；命中带待复核标记；BGM 只在人声和音乐明确叠加时判有，含糊返回未知。

## 三、在策略里的位置

- 图文帖：先走 image_recognition 取图内描述/OCR，再进证据 schema；参考图库只做人工或本地比对。
- 视频：走 frames_source 取帧；image_recognition 不覆盖视频。
- 音频：voiceprint 只作辅助证据；不单独定性；未开启 scope 时不跑。
- 误报约束：图片同源、声纹命中都只是证据，不直接等于可处置；仍需政策层和人工复核。
当前库状态
- 图文识别接口可用；参考图库 2 条，均为 other 非车条目，has_embedding=false，自动比对未开。
- 声纹接口可用；库 2 条：1 条 speaker（has_embedding=true）、1 条 bgm（has_embedding=false），尚无已验证的业务命中。
- 接口存在不等于能力已验证；库小/无业务命中只能记未知，不能判有，也不能判没有。

