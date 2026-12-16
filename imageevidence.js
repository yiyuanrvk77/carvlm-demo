// 图文帖「内嵌图识别」证据：接口结果 -> 统一证据 -> 判定提示。
// 一期边界：只处理图文帖内嵌图；视频不走这条；参考图库只建档、不做自动比对。
// 真实接口：GET /api/v1/tasks/{task_id}/image-recognition

export const TARGET = ['理想', 'L7', 'L8', 'L9', 'Li'];
export const OTHER = ['问界', '比亚迪', '奔驰', '宝马', '奥迪', '五菱', '特斯拉', '小米', '极石', '江铃', '坦克', '路虎', '大众', '赛力斯', 'AITO'];
const CAR_WORDS = ['车', 'SUV', 'MPV', '轿车', '面包车', '货车', '皮卡'];
const VIOLATION = ['违停', '乱停', '占道', '占用', '加塞', '逆行', '压线', '跨线', '堵', '停在', '消防通道', '禁停', '斜停', '占位', '压住', '骑跨', '堵通道', '压警示带'];
const COMMENT_MARK = /(回复|点赞|热评|评论|留言|弹幕|转发|网友|@|＠)/;
const CHAT_MARK = /(聊天|对话|微信|群聊|消息记录|气泡|截图)/;
const UI_MARK = /(车机|中控|设置|导航|OTA|VLA|版本|界面|按钮|主页|订单|地图|仪表)/;
const SCREENSHOT_MARK = /(截图|截屏|海报|梗图|示意图|配图)/;
const PUBLISHER_MARK = /(我发|本人|发布者|自己的|我写|我说|我的车|我拍)/;

export function classifyImageKind(caption = '', ocr = '') {
  const text = String(caption) + ' ' + String(ocr);
  if (CHAT_MARK.test(text) && /(聊天|对话|微信|群聊|消息记录)/.test(text)) return 'chat_screenshot';
  if (COMMENT_MARK.test(text) && /(评论|回复|留言|弹幕|热评|截图)/.test(text)) return 'comment_screenshot';
  if (UI_MARK.test(text)) return 'ui';
  if (SCREENSHOT_MARK.test(text) && !CAR_WORDS.some(w => String(caption).includes(w))) return 'screenshot';
  return 'photo';
}

export function classifyTextSource(kind, caption = '') {
  if (PUBLISHER_MARK.test(String(caption))) return 'publisher';
  if (kind === 'comment_screenshot' || kind === 'chat_screenshot') return 'third_party';
  if (kind === 'ui') return 'publisher';
  if (kind === 'screenshot') return 'unknown';
  return 'publisher';
}

export function guessSubject(caption = '', ocr = '') {
  const text = String(caption) + ' ' + String(ocr);
  if (OTHER.some(b => text.includes(b))) return 'other';
  if (TARGET.some(b => text.includes(b))) return 'target';
  return 'unknown';
}

function safeTime(iso) {
  const t = Date.parse(iso || '');
  return Number.isFinite(t) ? t : Date.now();
}

export function normalizeImageRecognition(raw = {}, opts = {}) {
  const fetchedAt = opts.fetched_at || new Date().toISOString();
  const items = Array.isArray(raw.results) ? raw.results : (Array.isArray(raw.items) ? raw.items : []);
  const enabled = raw.image_recognition_enabled === true || items.length > 0;
  const seen = new Set();
  const results = [];

  for (const it of items) {
    const caption = String(it.caption || it.description || it.vlm_text || '').trim();
    const ocr = String(it.ocr_text || it.text || '').trim();
    const kind = it.image_kind || classifyImageKind(caption, ocr);
    const source = it.text_source || classifyTextSource(kind, caption);
    const subject = it.subject_guess || guessSubject(caption, ocr);
    const hash = String(it.content_hash || it.image_hash || '');
    const dedupeKey = hash || String(it.image_url || it.url || '') || String(it.image_index ?? results.length);
    if (seen.has(dedupeKey)) continue;
    seen.add(dedupeKey);
    const usable = source !== 'third_party' && (caption.length + ocr.length > 0);
    results.push({
      image_index: it.image_index ?? it.frame ?? results.length,
      image_url: it.image_url || it.url || '',
      content_hash: hash,
      caption,
      ocr_text: ocr,
      image_kind: kind,
      text_source: source,
      subject_guess: subject,
      usable,
      reason_if_not: usable ? '' : '图内文字来自评论/聊天截图，不算发布者表达',
      fetched_at: fetchedAt,
      expires_at: new Date(safeTime(fetchedAt) + 3600 * 1000).toISOString(),
    });
  }

  const explicitDisabled = raw.image_recognition_enabled === false;
  const status = explicitDisabled ? 'disabled' : results.length ? 'ok' : 'empty';
  const counts = {
    total: results.length,
    usable: results.filter(r => r.usable).length,
    third_party: results.filter(r => r.text_source === 'third_party').length,
    target: results.filter(r => r.subject_guess === 'target').length,
    other: results.filter(r => r.subject_guess === 'other').length,
  };
  return { task_id: raw.task_id || opts.task_id || '', enabled, status, fetched_at: fetchedAt, count: results.length, counts, results };
}

export function toEvidence(rec = {}, opts = {}) {
  const n = rec.status ? rec : normalizeImageRecognition(rec, opts);
  const textLines = [];
  const vehicles = [];
  let ocrChars = 0;
  for (const r of n.results) {
    if (r.ocr_text) {
      ocrChars += r.ocr_text.length;
      textLines.push({
        frame: r.image_index, text: r.ocr_text, kind: '图内文字',
        source: 'image_ocr', image_kind: r.image_kind, text_source: r.text_source,
        usable: r.usable, reason_if_not: r.reason_if_not, url: r.image_url,
      });
    }
    if (r.caption) {
      vehicles.push({
        index: r.image_index, has_car: CAR_WORDS.some(w => r.caption.includes(w)),
        badge: r.subject_guess, caption: r.caption.slice(0, 80),
        image_kind: r.image_kind, text_source: r.text_source,
        usable: r.usable, url: r.image_url,
      });
    }
  }
  const usableResults = n.results.filter(r => r.usable);
  const allText = usableResults.map(r => (r.caption + ' ' + r.ocr_text)).join(' ');
  const violation = VIOLATION.filter(w => allText.includes(w));
  const targetHit = usableResults.some(r => r.subject_guess === 'target');
  const otherHit = usableResults.find(r => r.subject_guess === 'other');
  return {
    ...n,
    text_lines: textLines,
    vehicles,
    ocr_chars: ocrChars,
    signals: { violation, target: targetHit, other: otherHit ? otherHit.subject_guess : null },
  };
}

export function judgeImageEvidence(rec = {}, opts = {}) {
  const e = toEvidence(rec, opts);
  if (e.status === 'disabled') return { verdict: '挂起', why: '任务未开启图内识别（image_recognition_enabled=false）', evidence: e };
  if (e.status === 'empty') return { verdict: '挂起', why: '没有可识别的内嵌图（或任务解析失败）', evidence: e };
  if (!e.counts.usable) return { verdict: '挂起', why: '只有评论/聊天截图，不算发布者表达', evidence: e };
  if (e.signals.other && !e.signals.target) return { verdict: '不可处置', why: '图内主体是他牌：' + e.signals.other, evidence: e };
  if (e.signals.violation.length && e.signals.target) return { verdict: '可处置-疑似', why: '图内主体为目标车，且含违规事实：' + e.signals.violation.join('/'), evidence: e };
  if (e.signals.violation.length) return { verdict: '挂起', why: '有违规字样，但图内没有目标主体', evidence: e };
  if (e.ocr_chars >= 6) return { verdict: '挂起', why: '只有图内文字，没有违规事实', evidence: e };
  return { verdict: '挂起', why: '图内信息不足', evidence: e };
}

export function fetchImageRecognition({ base = '', token = '', taskId = '', fetched_at = '' } = {}) {
  if (!taskId) return Promise.reject(new Error('缺少 task_id'));
  return fetch(base.replace(/\/$/, '') + '/api/v1/tasks/' + encodeURIComponent(taskId) + '/image-recognition', {
    headers: token ? { Authorization: 'Bearer ' + token } : {},
  }).then(async r => {
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    if (j.code !== 0) throw new Error(j.message || '接口返回 code=' + j.code);
    return normalizeImageRecognition(j.data || {}, { task_id: taskId, fetched_at });
  });
}

// 数字员工 / 内容 id 入口：按 news_uuid 查一条内容的所有内嵌图识别结果。
// 平台接口：GET /api/v1/image-recognition/results?news_uuid=...
// 历史任务若未开启 image_recognition，返回 total=0，不报错，前端标 empty。
export function fetchImageRecognitionByContent({ base = '', token = '', contentId = '', fetched_at = '' } = {}) {
  if (!contentId) return Promise.reject(new Error('缺少 content_id'));
  return fetch(base.replace(/\/$/, '') + '/api/v1/image-recognition/results?news_uuid=' + encodeURIComponent(contentId), {
    headers: token ? { Authorization: 'Bearer ' + token } : {},
  }).then(async r => {
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    if (j.code !== 0) throw new Error(j.message || '接口返回 code=' + j.code);
    const data = j.data || {};
    const rawItems = Array.isArray(data) ? data : (data.items || data.results || []);
    const items = [];
    for (const it of rawItems) {
      if (Array.isArray(it.images)) items.push(...it.images);
      else items.push(it);
    }
    return normalizeImageRecognition({
      task_id: contentId,
      image_recognition_enabled: true,
      items,
    }, { task_id: contentId, fetched_at });
  });
}
