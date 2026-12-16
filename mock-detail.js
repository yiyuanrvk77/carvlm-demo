// 无接口时的示例详情（与真实接口结构一致：result.frames[] + ocr_text/vlm_text）
export const TASK = {
  task_id: 'demo-0000-0000-0000-000000000000',
  title: '示例：夜间城市道路，深色 SUV 越过中心黄线（已脱敏）',
  url: 'https://www.douyin.com/video/…',
  platform_name: '抖音', unit_type: 'video', status: 'completed',
  strategy_id: 'collect', created_at: '2026-12-16 14:20:11', analysed_at: '2026-12-16 14:20:38',
  result: {
    title: '示例：夜间城市道路，深色 SUV 越过中心黄线（已脱敏）',
    platform_name: '抖音', parse_service: 'claw', post_status: '正常',
    media: [{ type: 'video' }],
    asr_segments: [],
    stages: { parse: 'done', analyse: 'done' },
    frames: [
      { frame_index: 1, url: 'assets/demo.png', ocr_text: '12月11日晚9点左右<位置已脱敏>自北向南行驶', vlm_text: '夜间城市多车道，深色SUV越过中心黄色分隔线' },
      { frame_index: 2, url: 'assets/demo.png', ocr_text: '一辆<主体>为超过前车在路口实线变道加速逆行超车', vlm_text: '深色SUV在对向车道内，与来车形成交汇' },
      { frame_index: 3, url: 'assets/demo.png', ocr_text: '<不可辨>', vlm_text: '夜间低照度，车辆轮廓可辨，车牌不可辨识' },
    ],
  },
};
