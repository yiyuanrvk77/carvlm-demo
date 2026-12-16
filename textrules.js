// 文本口径：把 AILU 指出的四条「边界线」写成可执行规则。
// 只吃标题/标签/正文/评论/封面 OCR，不调模型。四条线各自有正反例（见 test/textrules.test.mjs）。

// ① 梗词 / 梗句
// 只出现梗词（听曲识车、理想进行曲）→ 线索，不判；
// 标题是完整梗句（主语 + 场景/动作）→ 归因成立。
const MEME_FULL = /小曲一响.{0,6}理想(登场|来了|出场)/;
const MEME_KEYWORD = /(听曲识车|理想进行曲|依旧听曲识车)/;

export function memeStrength(title = '') {
  if (MEME_FULL.test(title)) return 'full';
  if (MEME_KEYWORD.test(title)) return 'keyword';
  return 'none';
}

// ② 话题标签 / 标题
// 只挂 #理想停车位 这类标签、标题没主体 → 不成立；
// 标题把主体写进去（理想停车法 / 理想车主…）→ 成立。
export const SUBJECT_WORDS = ['理想', 'L7', 'L8', 'L9', 'Li'];
export const SCENE_WORDS = ['停车', '违停', '加塞', '变道', '逆行', '压线', '跨线', '别车', '占道', '车主', '开车', '行车'];

export function titleHasSubject(title = '') {
  const t = String(title).replace(/#\S+/g, ''); // 标签不算标题
  return SUBJECT_WORDS.some(w => t.includes(w));
}
export function tagOnly(tags = []) {
  return tags.some(t => SUBJECT_WORDS.some(w => t.includes(w)));
}

// ③ 评论 / 截图 / 转发
// 发布者自己说的（含谐音代称「理他们」）→ 算发布者表达；
// 纯 //@ 转发链 → 不算；转贴别人聊天截图 → 算（截图是发布者放上来的）。
export function commentSource(body = '', opts = {}) {
  const b = String(body);
  if (opts.screenshot) return 'screenshot';
  const reposts = (b.match(/\/\/@/g) || []).length;
  if (reposts >= 2 && !opts.originalText) return 'quote_chain';
  if (/理他们|理他|理想/.test(b) && reposts < 2) return 'publisher';
  return 'none';
}

// ④ 没有画面时怎么办
// 视频号：封面 OCR 就是唯一证据，读到「主体 + 事件」→ 可处置（标 cover_only）；
// 小红书无 token：只能按文案判，文案是求助/讨论 → 不成立。
export function noFrameVerdict(c) {
  if (c.coverOcr && /理想/.test(c.coverOcr) && /(挑战|迎战|违停|加塞|逆行|占道|别)/.test(c.coverOcr)) {
    return { verdict: '可处置', basis: 'cover_ocr', why: '封面 OCR 含主体+事件（cover_only，需人工确认）' };
  }
  const t = String(c.title || '');
  if (/(该如何|怎么办|求助|请教|大家说|是不是)/.test(t) && titleHasSubject(t)) {
    return { verdict: '不可处置', basis: 'caption_request', why: '文案是求助/讨论，不是指控事实' };
  }
  return { verdict: '挂起', basis: 'none', why: '无画面且文案不足以定性' };
}

// 总口径：画面证据优先 → 标题 → 评论 → 标签 → 梗句 → 无画面兜底
export function decideWithRules(c, frameSignal) {
  if (frameSignal && frameSignal.verdict) return { ...frameSignal, basis: 'frame' };

  const t = c.title || '';
  const meme = memeStrength(t);

  if (meme === 'full') return { verdict: '可处置', basis: 'meme_full', why: '标题是完整梗句（主体+场景），归因成立' };

  // 没有画面时，先走「无画面」分支（求助/讨论类不属于指控）
  if ((c.frames || 0) === 0 || c.noFrame) {
    const nf = noFrameVerdict(c);
    if (nf.basis !== 'none') return nf;
  }

  const tNoTags = String(t).replace(/#\S+/g, '');
  if (titleHasSubject(t) && SCENE_WORDS.some(w => tNoTags.includes(w))) {
    return { verdict: '可处置', basis: 'title', why: '标题把主体写进事件（不是只挂标签）' };
  }

  const cs = commentSource(c.body || '', { screenshot: c.screenshot, originalText: c.originalText });
  if (cs === 'publisher') return { verdict: '可处置', basis: 'comment_publisher', why: '发布者自己的话术（含谐音代称）' };
  if (cs === 'screenshot') return { verdict: '可处置', basis: 'comment_screenshot', why: '转贴的截图由发布者放上来，算其表达' };
  if (cs === 'quote_chain') return { verdict: '不可处置', basis: 'quote_chain', why: '整条是 //@ 转发链，链中内容不算发布者表达' };

  if (meme === 'keyword') return { verdict: '不可处置', basis: 'meme_keyword', why: '只有梗词，属线索，不构成主体归因' };

  if (tagOnly(c.tags || [])) return { verdict: '不可处置', basis: 'tag_only', why: '只挂话题标签，主体未进入标题或正文' };

  return { verdict: '挂起', basis: 'none', why: '没有可归因的表达' };
}
