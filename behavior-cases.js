// 由 gen script 生成：第一批行为类 8 条的 L2 逐帧观测（已脱敏）
export const BEHAVIOR_CASES = [
 {
  "no": 10,
  "label": "变道（非加塞）",
  "expected": "可处置",
  "frames": 5,
  "windows": [
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "正常行驶",
      "frame": "1",
      "what": "前方黑色轿车与右侧白色面包车均在各自车道内，车轮未压车道线，处于跟车缓行状态"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "前方黑色轿车与右侧白色面包车仍在各自车道内，车轮未压车道线，保持跟车缓行"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "前方黑色轿车在车道内行驶，左侧白色轿车从相邻车道驶过，车轮均未压车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "前方黑色SUV在车道内行驶，右侧白色面包车与摩托车在相邻车道通行，车轮均未压车道线"
     }
    ]
   },
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "正常行驶",
      "frame": "1",
      "what": "本车处于同向车道内，前方黑色轿车、右侧面包车均在各自车道内正常行驶，车轮未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "本车与前方黑色轿车均在同向车道内正常行驶，车轮未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "本车与前方黑色SUV均在同向车道内正常行驶，车轮未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "本车在同向车道内正常行驶，前方远处车辆均在各自车道内行驶，车轮未跨越车道线"
     }
    ]
   }
  ]
 },
 {
  "no": 11,
  "label": "骑跨车道线",
  "expected": "可处置",
  "frames": 3,
  "windows": [
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "加塞",
      "frame": "1",
      "what": "黑色SUV的左前轮压在本车所在车道的白色实线上，车身大部分处于相邻车道，车头朝向本车所在车道，呈现向本车所在车道并入的姿态。"
     },
     {
      "behavior": "加塞",
      "frame": "2",
      "what": "黑色SUV的左前轮仍压在本车所在车道的白色实线上，车身进一步向本车所在车道靠拢，车头完全朝向本车所在车道，并入姿态更明显。"
     },
     {
      "behavior": "加塞",
      "frame": "3",
      "what": "黑色SUV的左前轮依旧压在本车所在车道的白色实线上，车身位置与上一帧基本一致，保持向本车所在车道并入的姿态。"
     }
    ]
   },
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "加塞",
      "frame": "1",
      "what": "黑色SUV的左前轮压在本车所在车道的车道线上，车身大部分处于相邻车道，车头朝向本车所在车道，处于切入本车道的状态"
     },
     {
      "behavior": "加塞",
      "frame": "2",
      "what": "黑色SUV的左前轮仍压在本车所在车道的车道线上，车身进一步向本车所在车道偏移，车头完全进入本车道范围"
     },
     {
      "behavior": "加塞",
      "frame": "3",
      "what": "黑色SUV的左前轮仍压在本车所在车道的车道线上，车身持续向本车所在车道靠近，切入动作未完成"
     }
    ]
   }
  ]
 },
 {
  "no": 13,
  "label": "主体+贬损文案（动作不可辨）",
  "expected": "可处置",
  "frames": 8,
  "windows": [
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "变道",
      "frame": "3",
      "what": "银色轿车从左侧车道向中间车道偏移，车轮压过车道分隔线，完成变道"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "银色轿车在中间车道内正常行驶，车轮未触碰车道线"
     }
    ]
   },
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "变道",
      "frame": "4",
      "what": "白色MPV的车轮与车道线发生偏移，从当前车道向右侧相邻车道移动，完成变道动作"
     }
    ]
   }
  ]
 },
 {
  "no": 14,
  "label": "文案-画面不一致",
  "expected": "可处置",
  "frames": 2,
  "windows": [
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "停驶占道",
      "frame": "1,2",
      "what": "可见车辆左后轮压在左侧白色车道线上，车身处于静止状态，占据相邻车道的部分空间"
     }
    ]
   },
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "停驶占道",
      "frame": "1",
      "what": "可见黑色SUV的左侧车轮与左侧白色车道线的相对位置，车辆处于静止状态，未出现变道、压线等其他行驶动作"
     }
    ]
   }
  ]
 },
 {
  "no": 15,
  "label": "后段动作（21–24s 才发生）",
  "expected": "可处置",
  "frames": 17,
  "windows": [
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "正常行驶",
      "frame": "1",
      "what": "前方白色MPV在本车道内排队缓行，左右两侧车辆均在相邻车道内行驶，本车跟随前车前进"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "前方白色MPV仍在本车道内，左侧黑色轿车在相邻车道行驶，右侧黑色SUV在相邻车道行驶，本车继续跟随前车前进"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "前方白色MPV在本车道内，左侧白色轿车在相邻车道行驶，右侧黑色SUV在相邻车道行驶，本车继续跟随前车前进"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "前方白色MPV在本车道内，左侧白色轿车在相邻车道行驶，右侧黑色SUV在相邻车道行驶，本车继续跟随前车前进"
     }
    ]
   },
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "无",
      "frame": "1",
      "what": "可见白色MPV、白色轿车、黑色SUV等车辆均在各自车道内排队缓行，车轮未跨越车道线，无变道、加塞、逆行等违规行驶特征"
     },
     {
      "behavior": "无",
      "frame": "2",
      "what": "可见白色MPV、白色轿车、黑色SUV等车辆仍在各自车道内排队缓行，车轮未跨越车道线，无变道、加塞、逆行等违规行驶特征"
     },
     {
      "behavior": "无",
      "frame": "3",
      "what": "可见黑色SUV停在收费通道内，车轮未跨越车道线，无变道、加塞、逆行等违规行驶特征"
     },
     {
      "behavior": "无",
      "frame": "4",
      "what": "可见黑色SUV停在收费通道内，车轮未跨越车道线，无变道、加塞、逆行等违规行驶特征"
     }
    ]
   }
  ]
 },
 {
  "no": 16,
  "label": "反讽无对应事实",
  "expected": "不可处置",
  "frames": 13,
  "windows": [
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "停驶占道",
      "frame": "1",
      "what": "白色MPV车轮静止，停在路口停止线前，未越过车道线"
     },
     {
      "behavior": "停驶占道",
      "frame": "2",
      "what": "白色MPV车轮位置无位移，保持静止停在路口停止线前"
     },
     {
      "behavior": "停驶占道",
      "frame": "3",
      "what": "白色MPV车轮位置无位移，保持静止停在路口停止线前"
     },
     {
      "behavior": "停驶占道",
      "frame": "4",
      "what": "白色MPV车轮位置无位移，保持静止停在路口停止线前"
     }
    ]
   },
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "无",
      "frame": "3",
      "what": "白色厢式三轮车占据画面左侧，仅可见驾驶室侧窗、车门与货厢侧板，车轮被车身完全遮挡，无法观察到车轮与车道线的相对位置关系，无可见的违规行驶动作。"
     }
    ]
   }
  ]
 },
 {
  "no": 17,
  "label": "未见横向位移",
  "expected": "不可处置",
  "frames": 16,
  "windows": [
   {
    "confidence": 0.8,
    "behaviors": [
     {
      "behavior": "正常行驶",
      "frame": "1",
      "what": "前方黑色SUV车轮位于当前车道内，未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "前方黑色SUV车轮仍位于当前车道内，未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "前方黑色SUV车轮仍位于当前车道内，未跨越车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "前方黑色SUV车轮仍位于当前车道内，未跨越车道线"
     }
    ]
   },
   {
    "confidence": 0.9,
    "behaviors": [
     {
      "behavior": "正常行驶",
      "frame": "1",
      "what": "前方黑色SUV与银色轿车均在各自车道内，车轮未压车道线，处于缓行状态"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "左侧白色MPV从相邻车道驶过，所有车辆车轮均未压车道线"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "所有车辆车轮均未压车道线，保持在各自车道内缓行"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "银色轿车向右侧车道移动，车轮未压车道线，完成变道"
     }
    ]
   }
  ]
 },
 {
  "no": 32,
  "label": "低置信嫌疑",
  "expected": "不可处置",
  "frames": 14,
  "windows": [
   {
    "confidence": 0.85,
    "behaviors": [
     {
      "behavior": "变道",
      "frame": "1",
      "what": "黑色SUV的车轮压在右侧车道的白色实线上，车身处于相邻车道之间，正在完成向左变道的动作"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "黑色SUV的车轮完全进入中间车道，车身摆正，沿车道向前行驶"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "黑色SUV的车轮保持在中间车道内，跟随前方车辆向前行驶"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "黑色SUV的车轮仍在中间车道内，与前方车辆保持安全距离行驶"
     }
    ]
   },
   {
    "confidence": 0.8,
    "behaviors": [
     {
      "behavior": "变道",
      "frame": "1",
      "what": "可见左侧银色轿车的车轮与车道线相对位置发生变化，从左侧车道向中间车道偏移"
     },
     {
      "behavior": "正常行驶",
      "frame": "2",
      "what": "可见前方红色轿车的车轮始终处于同一车道内，未出现压线或跨线情况"
     },
     {
      "behavior": "正常行驶",
      "frame": "3",
      "what": "可见前方银色轿车的车轮始终处于同一车道内，未出现压线或跨线情况"
     },
     {
      "behavior": "正常行驶",
      "frame": "4",
      "what": "可见前方银色轿车的车轮始终处于同一车道内，未出现压线或跨线情况"
     }
    ]
   }
  ]
 }
];
