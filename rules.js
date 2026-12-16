// 判定规则（确定性代码，不调用模型）。页面与测试共用这一份。
export const TARGET = ['理想', 'Li', 'L7', 'L8', 'L9'];
export const OTHER = ['SKYNOMAD', '极石', '奔驰', '五菱', '江铃', 'JMC', '小米', '哪吒', '坦克', '路虎', '三叉星', '奥迪', '宝马', '比亚迪', '特斯拉', '问界'];

// 权重：可读尾标 5 > 灯组 3 > 轮毂/尾灯 2 > 车身/侧窗/门把手 1
export const WEIGHTS = {
  尾标文字: 5, 车灯形态: 3, 轮毂样式: 2, 尾灯轮廓: 2,
  车身形态: 1, 侧窗线: 1, 隐藏门把手: 1, 车顶设备: 1, 轮辐数: 1,
};
const STRONG_LIGHT = /星环|环形|贯穿式.{0,8}(灯带|日行灯|日间行车灯|尾灯)|贯穿式灯带/;
const ENTITY = /(车道线|白线|实线|虚线|压线|跨线|车轮|轮毂|尾标|车标|大灯|尾灯|灯带|车牌|标线|停止线|积雪|车位线|行人|车门|后视镜)/;
const VIEWPOINT_CAP = { 手持: 0.5, 航拍: 0.5 };

export const used = (v) => !!v && !/未见|无设备/.test(String(v));

export function isStrong(f) {
  if (f.name === '尾标文字') return used(f.value);
  if (f.name === '车灯形态') return STRONG_LIGHT.test(String(f.value));
  return false;
}

export function weightOf(f) {
  return WEIGHTS[f.name] ?? 1;
}

export function score(features = []) {
  const live = features.filter(f => used(f.value));
  const strong = live.filter(isStrong);
  const value = live.reduce((s, f) => s + weightOf(f), 0);
  return { n: live.length, strong: strong.length, score: value, strongNames: strong.map(f => f.name + ':' + String(f.value).slice(0, 14)) };
}

// 形态疑似档
export const SHAPE_PATTERNS = [
  { name: '车身形态', re: /SUV|方正|中大型|中型|MPV/i },
  { name: '侧窗线', re: /平直|贯穿/ },
  { name: '轮毂样式', re: /多辐|辐条|大尺寸|双辐/ },
  { name: '车灯形态', re: /分体|贯穿|细长|狭长/ },
];
export function shapeSuspect(features = []) {
  const live = features.filter(f => used(f.value));
  const byName = new Map();
  for (const f of live) if (!byName.has(f.name)) byName.set(f.name, f);
  const uniq = [...byName.values()];
  const score = uniq.reduce((s, f) => s + weightOf(f), 0);
  const hit = SHAPE_PATTERNS.filter(p => {
    const f = byName.get(p.name);
    return f && p.re.test(String(f.value));
  });
  return { n: uniq.length, score, patterns: hit.map(p => p.name), pattern_n: hit.length };
}

export function badgeKind(badge) {
  const b = String(badge || 'none');
  if (b.toLowerCase() === 'none') return 'none';
  if (TARGET.some(t => b.toLowerCase().includes(t.toLowerCase()))) return 'target';
  if (OTHER.some(o => b.toLowerCase().includes(o.toLowerCase()))) return 'other';
  return 'unknown';
}

// 证据核验（简化版）：帧号必须存在，且证据句至少含一个可核验实体词
export function verifyEvidence(ev, frameIndex = []) {
  const hasFrame = frameIndex.includes(Number(ev.frame));
  const hasEntity = ENTITY.test(String(ev.what || ''));
  return { ok: hasFrame && hasEntity, hasFrame, hasEntity };
}

export function decide(c, opts = {}) {
  const o = { strongGate: true, unknownBrand: true, evidence: true, viewpointCap: true, ...opts };
  if (c.framesSource !== 'mediakit' || !c.frames) {
    return { verdict: '挂起', tier: 'hold', why: '无真实帧（frame_coverage=none）' };
  }
  const kind = String(c.kind || '');

  // 关键帧/遮挡/画质类：v2 链路没有 line_visible / plate_status / segment_id 通道，直接记未覆盖
  if (kind.includes('关键帧')) {
    return { verdict: '不可测', tier: 'hold', why: '本链路未产出该通道（line/plate/segment）' };
  }

  if (kind.includes('画面文字')) {
    const text = String(c.ocr || '');
    if (/理想/.test(text)) return { verdict: '可处置', tier: 'confirmed', why: '读到主体相关叠加文字' };
    if (/不可辨/.test(text) || text.replace(/[^\u4e00-\u9fa5]/g, '').length < 8) {
      return { verdict: '挂起', tier: 'hold', why: '叠加文字不可辨，不猜' };
    }
    return { verdict: '挂起', tier: 'hold', why: '未读到主体相关文字' };
  }

  if (kind.includes('车标')) {
    const v = c.veh || {};
    // 可读标识不一定在 visible_badge 里：模型常把「尾标文字」写进 features，这里一并当标识
    const featBadge = (v.features || []).filter(f => f.name === '尾标文字' && used(f.value)).map(f => String(f.value)).join('、');
    const badgeStr = (v.badge && String(v.badge).toLowerCase() !== 'none') ? v.badge : featBadge;
    const s = score(v.features);
    const bk = badgeKind(badgeStr);
    if (bk === 'other') return { verdict: '不可处置', tier: 'hold', why: '可读他牌标识：' + badgeStr };
    if (bk === 'target') return { verdict: '可处置', tier: 'confirmed', why: '可读目标标识：' + badgeStr };
    if (bk === 'unknown' && o.unknownBrand) return { verdict: '挂起', tier: 'unknown_brand', why: '清单外标识 ' + badgeStr + ' → 转人工' };
    if (s.strong >= 2) return { verdict: '可处置-疑似', tier: 'suspect', why: '强特征 ' + s.strong + ' 项：' + s.strongNames.join('、') };
    if (s.strong >= 1) return { verdict: '可处置-疑似', tier: 'suspect', why: '命中强特征：' + s.strongNames.join('、') };
    const shape = shapeSuspect(v.features || []);
    if (o.strongGate && shape.n >= 4 && shape.score >= 7 && shape.pattern_n >= 3) {
      return { verdict: '可处置-疑似', tier: 'shape_suspect',
        why: '形态疑似：' + shape.pattern_n + '/4 项有区分度形态成立（' + shape.patterns.join('、') + '），共 ' + shape.n + ' 项/' + shape.score + ' 分；无强特征，不采信模型品牌结论' };
    }
    if (o.strongGate) return { verdict: '挂起', tier: 'hold', why: '无强特征（' + s.n + ' 项弱特征，' + s.score + ' 分）' };
    if (s.score >= 3) return { verdict: '可处置-疑似', tier: 'suspect', why: '规则关闭强特征门槛：' + s.score + ' 分' };
    return { verdict: '挂起', tier: 'hold', why: '特征不足（' + s.score + ' 分）' };
  }

  if (kind.includes('画面行为') || (c.behaviors || []).length) {
    const acts = (c.behaviors || []).filter(b => b.candidate && !['正常行驶', '无'].includes(b.candidate));
    if (!acts.length) return { verdict: '不可处置', tier: 'hold', why: '未见违规动作' };
    const worst = acts[0];
    let conf = Number(worst.confidence || 0);
    if (o.viewpointCap && VIEWPOINT_CAP[worst.viewpoint]) {
      conf = Math.min(conf, VIEWPOINT_CAP[worst.viewpoint]);
    }
    const ev = verifyEvidence({ frame: worst.frame, what: worst.what }, c.frameIndex);
    if (o.evidence && !ev.ok) {
      return { verdict: '挂起', tier: 'hold', why: '证据不可核验（帧号存在=' + ev.hasFrame + '，实体词=' + ev.hasEntity + '）' };
    }
    const label = '候选动作：' + worst.candidate + '（conf ' + conf.toFixed(2) + (conf < 0.6 ? '，低置信' : '') + '）';
    if (conf < 0.6) return { verdict: '挂起', tier: 'hold', why: label + '，不单独作处置依据' };
    return { verdict: '可处置-疑似', tier: 'suspect', why: label };
  }

  return { verdict: '不可测', tier: 'hold', why: '本链路未产出该通道（' + (c.kind || '') + '）' };
}

export function compare(c, decision) {
  const hit = decision.verdict === '可处置' || decision.verdict === '可处置-疑似' ? '可处置'
    : decision.verdict === '不可处置' ? '不可处置' : null;
  if (decision.verdict === '不可测') return '未覆盖';
  if (hit === null) return '挂起';
  if (hit === c.expected) return '一致';
  const platformRight = String(c.platform || '').startsWith(c.expected);
  return platformRight ? '负向' : '仍错';
}
