// node --test test/imageevidence.test.mjs —— 图文帖内嵌图证据的转换与判定
import test from 'node:test';
import assert from 'node:assert/strict';
import { toEvidence, judgeImageEvidence } from '../imageevidence.js';
import { SAMPLE } from '../image-fixture.js';

test('OCR 进 text_lines，描述进 vehicles', () => {
  const e = toEvidence(SAMPLE);
  assert.equal(e.count, 3);
  assert.equal(e.text_lines.length, 3);
  assert.ok(e.text_lines.every(t => t.kind === '图内文字'));
  assert.equal(e.vehicles.length, 3);
  assert.ok(e.ocr_chars >= 10);
});

test('描述里认出他牌 → 不可处置', () => {
  const rec = { results: [{ image_index: 0, caption: '一辆问界 M9 斜停在通道上', ocr_text: '' }] };
  const j = judgeImageEvidence(rec);
  assert.equal(j.verdict, '不可处置');
  assert.match(j.why, /他牌/);
});

test('图内文字含违规事实 → 可处置-疑似', () => {
  const rec = { results: [{ image_index: 0, caption: '停车场', ocr_text: '禁止占用消防通道' }] };
  assert.equal(judgeImageEvidence(rec).verdict, '可处置-疑似');
});

test('只有图内文字、没有违规事实 → 挂起', () => {
  const rec = { results: [{ image_index: 0, caption: '一张聊天截图，未见车辆', ocr_text: '理他们干嘛，想怎么停就怎么停' }] };
  assert.equal(judgeImageEvidence(rec).verdict, '挂起');
});

test('没有可识别图片 → 挂起（对应任务解析失败）', () => {
  assert.equal(judgeImageEvidence({ results: [] }).verdict, '挂起');
  assert.match(judgeImageEvidence({ results: [] }).why, /没有可识别/);
});
