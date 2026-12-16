// 图文帖内嵌图识别结果（样例，结构与 GET /api/v1/tasks/{id}/image-recognition 一致）
// 真实数据要等平台跑通；这里用于演示证据如何并入判定链路。
export const SAMPLE = {
  task_id: 'demo-image-task',
  unit_type: 'mixed',
  image_recognition_enabled: true,
  results: [
    {
      image_index: 0,
      image_url: 'https://example.invalid/tmp/1h/abc.jpg',
      caption: '一辆白色中大型 SUV 斜停在两个车位之间，车轮压住车位分隔线，车尾朝向镜头',
      ocr_text: '理想 L6',
    },
    {
      image_index: 1,
      image_url: 'https://example.invalid/tmp/1h/def.jpg',
      caption: '停车场全景，地面标线清晰，画面中三辆车，其中一辆黑色 SUV 停在通道上',
      ocr_text: '禁止占用消防通道',
    },
    {
      image_index: 2,
      image_url: 'https://example.invalid/tmp/1h/ghi.jpg',
      caption: '一张聊天截图，深色背景，文字为对话内容，未见车辆',
      ocr_text: '理他们干嘛，想怎么停就怎么停',
    },
  ],
};
