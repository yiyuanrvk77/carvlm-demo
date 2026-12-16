// 行为通道校核：把 L2 的「候选动作」按可观测事实过一遍，再决定能不能定性。
// 动机：第一批 16 号把「停止线前排队」读成「停驶占道」，是模型给词、规则照单全收造成的过判。
// 规则只吃逐帧 what 文本里的可观测事实（压线/跨线、相对位置变化、停止线/车位线上下文）。

const CROSS = /(压线|压过|压在|跨越|跨线|骑跨|越线)/;
const APPROACH = /(向本车(道|侧)|靠拢|偏移|切入|并入|挤入)/;
const STOPLINE = /(停止线)/;
const NOT_CROSSED = /(未越过|未压线|未跨越|未触碰|未压)/;
const OCCUPY = /(占据|占用|堵|停在.*车道|占道)/;
const NORMAL = /(正常行驶|车道内|未压线|未跨越|无变道)/;

export function flatten(windows = []) {
  const by = new Map();
  for (const w of windows) for (const b of (w.behaviors || [])) {
    const f = String(b.evidence_frame ?? b.frame ?? '?');
    const key = f + '|' + b.behavior;
    if (!by.has(key)) by.set(key, { frame: f, candidate: b.behavior, what: String(b.what || ''), conf: w.confidence ?? 0.8 });
  }
  return [...by.values()];
}

export function judgeBehavior(windows = [], opts = {}) {
  const obs = flatten(windows);
  if (!obs.length) return { verdict: '挂起', behavior: '无', why: '没有任何逐帧观测', frames: [] };

  const illegal = obs.filter(o => o.candidate && !['正常行驶', '无'].includes(o.candidate));
  const crossFrames = new Set(illegal.filter(o => CROSS.test(o.what)).map(o => o.frame));
  const approachFrames = new Set(illegal.filter(o => APPROACH.test(o.what)).map(o => o.frame));
  const stoplineFrames = illegal.filter(o => STOPLINE.test(o.what) && NOT_CROSSED.test(o.what));
  const occupyFrames = illegal.filter(o => OCCUPY.test(o.what));
  const normalFrames = obs.filter(o => NORMAL.test(o.what));

  // ① 停止线 / 车位线前的静止，且明确未越线 → 不构成占道（修 16 号这类过判）
  if (stoplineFrames.length && !crossFrames.size) {
    return {
      verdict: '不可处置', behavior: '正常行驶', why: '停止线前静止且未越线，不构成停驶占道',
      frames: stoplineFrames.map(o => o.frame),
    };
  }

  // ② 跨线/压线要至少两帧可核验，单帧只到嫌疑
  if (crossFrames.size >= 2) {
    return { verdict: '可处置-疑似', behavior: '压线/跨线', why: `连续 ${crossFrames.size} 帧车轮压线`, frames: [...crossFrames] };
  }
  if (crossFrames.size === 1 && approachFrames.size >= 2) {
    return { verdict: '可处置-疑似', behavior: '加塞', why: '压线 1 帧 + 相对位置连续变化', frames: [...new Set([...crossFrames, ...approachFrames])] };
  }
  if (approachFrames.size >= 2) {
    return { verdict: '可处置-疑似', behavior: '加塞/强行并线', why: `相对位置连续 ${approachFrames.size} 帧变化`, frames: [...approachFrames] };
  }
  if (crossFrames.size === 1) {
    return { verdict: '挂起', behavior: '疑似压线', why: '只有单帧压线证据，不单独定性', frames: [...crossFrames] };
  }

  // ③ 静止占道：没有停止线上下文时，需要「占据通行空间」的描述才挂起，否则按正常
  if (occupyFrames.length) {
    return { verdict: '挂起', behavior: '停驶占道（待核）', why: '有占据描述但缺后方绕行等旁证，转人工', frames: occupyFrames.map(o => o.frame) };
  }

  if (normalFrames.length) return { verdict: '不可处置', behavior: '正常行驶', why: '逐帧均为车道内正常行驶', frames: normalFrames.map(o => o.frame) };

  return { verdict: '挂起', behavior: '不可判', why: '观测不足以定性', frames: obs.map(o => o.frame) };
}

// 深扫结果（动作段加密 8 帧）单独校核：候选词可以错，但逐帧观测与 person_actions 是事实。
const PERSON = /(下车|拦车|拍窗|堵车头|站在.*(车头|车前|本车)|走到.*(车头|车前|本车)|人车交互|争执)/;
const STRONG_LINE = /(压过|越过|跨过|压线|跨线|骑跨|车轮.*线|后轮.*线|前轮.*线)/;
const NEG_LINE = /(未|没有|无).{0,4}(压线|越过|跨线|骑跨)/;
const LANE_SHIFT = /((左|右|相邻|另一)侧?.{0,8}车道|进入.{0,8}车道|驶入.{0,8}车道|向.{0,6}偏移|靠拢|切入|并入)/;

export function judgeDeep(deep, fallbackWindows = []) {
  const w = (deep && deep.windows && deep.windows[0] && deep.windows[0].result) || null;
  if (!w || !Array.isArray(w.observations) || !w.observations.length) return judgeBehavior(fallbackWindows);

  const obs = w.observations;
  const person = (w.person_actions || []).filter(a => PERSON.test(String(a.action || '') + ' ' + String(a.detail || '')));
  const personFrames = [...new Set(person.map(a => String(a.frame)))];
  if (personFrames.length >= 1 && (personFrames.length >= 2 || /停驶|占道/.test(String(w.candidate || '')))) {
    const acts = [...new Set(person.map(a => a.action))].filter(Boolean);
    return { verdict: '可处置-疑似', behavior: '人车交互',
      why: `人车交互 ${personFrames.length} 帧：` + acts.join('、'),
      frames: personFrames };
  }

  const lineFrames = obs.filter(o => STRONG_LINE.test(String(o.what || '')) && !NEG_LINE.test(String(o.what || '')));
  const shiftFrames = obs.filter(o => LANE_SHIFT.test(String(o.what || '')));
  if (!lineFrames.length && !person.length && /正常行驶|无/.test(String(w.candidate || ''))) {
    return { verdict: '不可处置', behavior: '正常行驶', why: '深扫未见越线/人车交互，按正常行驶', frames: obs.map(o => String(o.frame)) };
  }
  if (lineFrames.length >= 1 && shiftFrames.length >= 2) {
    return { verdict: '可处置-疑似', behavior: '变道/压线',
      why: `逐帧观测含 ${lineFrames.length} 帧越线 + ${shiftFrames.length} 帧相对车道变化`,
      frames: [...new Set([...lineFrames, ...shiftFrames].map(o => String(o.frame)))] };
  }
  if (lineFrames.length >= 2) {
    return { verdict: '可处置-疑似', behavior: '压线/跨线', why: `逐帧观测连续 ${lineFrames.length} 帧压线`, frames: lineFrames.map(o => String(o.frame)) };
  }

  const normal = obs.filter(o => NORMAL.test(String(o.what || '')));
  if (!lineFrames.length && !shiftFrames.length && (normal.length >= Math.max(2, obs.length - 1))) {
    return { verdict: '不可处置', behavior: '正常行驶', why: '深扫逐帧均未见越线或相对车道变化', frames: normal.map(o => String(o.frame)) };
  }
  return { verdict: '挂起', behavior: '不可判', why: '深扫观测不足以定性', frames: obs.map(o => String(o.frame)) };
}

// 对照组：不做校核，模型给什么就是什么（v2.0 的做法）
export function naiveBehavior(windows = []) {
  const obs = flatten(windows).filter(o => o.candidate && !['正常行驶', '无'].includes(o.candidate));
  if (!obs.length) return { verdict: '不可处置', behavior: '正常行驶', why: '模型未报违规动作', frames: [] };
  return { verdict: '可处置-疑似', behavior: obs[0].candidate, why: '模型报告 ' + obs[0].candidate + '，直接采信', frames: obs.map(o => o.frame) };
}
