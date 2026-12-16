// 图文帖「内嵌图识别」证据：把 /api/v1/tasks/{id}/image-recognition 的结果
// 转成和视频通道同构的证据（text_lines + vehicles），供判定层直接吃。
// 一期边界：只处理图文帖内嵌图，视频不抽帧；参考图库自动比对还没开。

const CAR_WORDS = ['车', 'SUV', 'MPV', '轿车', '面包车', '货车'];
const TARGET = ['理想', 'L7', 'L8', 'L9', 'Li'];
const OTHER = ['问界', '比亚迪', '奔驰', '宝马', '奥迪', '五菱', '特斯拉', '小米', '极石', '江铃', '坦克', '路虎'];
const VIOLATION = ['违停', '乱停', '占道', '占用', '加塞', '逆行', '压线', '跨线', '堵', '停在', '消防通道', '禁停'];

export function toEvidence(rec) {
  const items = (rec && rec.results) || [];
  const textLines = [];
  const vehicles = [];
  let ocrChars = 0;

  for (const it of items) {
    const idx = it.image_index ?? it.frame ?? textLines.length;
    const ocr = String(it.ocr_text || it.text || '').trim();
    const cap = String(it.caption || it.description || it.vlm_text || '').trim();
    if (ocr) {
      ocrChars += ocr.length;
      textLines.push({ frame: idx, text: ocr, kind: '图内文字', source: 'image_ocr', url: it.image_url || it.url || '' });
    }
    if (cap) {
      const brand = OTHER.find(b => cap.includes(b)) || TARGET.find(b => cap.includes(b)) || 'none';
      vehicles.push({
        index: idx, has_car: CAR_WORDS.some(w => cap.includes(w)),
        badge: brand, caption: cap.slice(0, 80), url: it.image_url || it.url || '',
      });
    }
  }

  const allText = textLines.map(t => t.text).join(' ') + ' ' + vehicles.map(v => v.caption).join(' ');
  const violation = VIOLATION.filter(w => allText.includes(w));
  const targetHit = TARGET.some(w => allText.includes(w));
  const otherHit = vehicles.find(v => OTHER.includes(v.badge));

  return {
    count: items.length,
    text_lines: textLines,
    vehicles,
    ocr_chars: ocrChars,
    signals: { violation, target: targetHit, other: otherHit ? otherHit.badge : null },
  };
}

// 证据 → 判定提示（仍交给原来的规则链，这里只给"能不能进判定"）
export function judgeImageEvidence(rec) {
  const e = toEvidence(rec);
  if (!e.count) return { verdict: '挂起', why: '没有可识别的内嵌图（或任务解析失败）', evidence: e };
  if (e.signals.other) return { verdict: '不可处置', why: '图内主体是他牌：' + e.signals.other, evidence: e };
  if (e.signals.violation.length) return { verdict: '可处置-疑似', why: '图内文字/描述含违规事实：' + e.signals.violation.join('/'), evidence: e };
  if (e.ocr_chars >= 6) return { verdict: '挂起', why: '只有图内文字，没有违规事实', evidence: e };
  return { verdict: '挂起', why: '图内信息不足', evidence: e };
}
