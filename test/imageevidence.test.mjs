// node --test test/imageevidence.test.mjs —— 图文帖内嵌图证据的转换与判定
import test from 'node:test';
import assert from 'node:assert/strict';
import { toEvidence, judgeImageEvidence, normalizeImageRecognition, classifyImageKind, classifyTextSource } from '../imageevidence.js';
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
  const rec = { results: [{ image_index: 0, caption: '停车场里一辆理想 L6 斜停，占用消防通道', ocr_text: '理想 L6 禁止占用消防通道' }] };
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


test('图类型：照片 / 评论截图 / 聊天截图', () => {
  assert.equal(classifyImageKind('一辆白色 SUV 斜停在车位', '理想 L6'), 'photo');
  assert.equal(classifyImageKind('一张评论截图，网友回复：理他们干嘛', '回复 19 赞'), 'comment_screenshot');
  assert.equal(classifyImageKind('一张聊天截图，群聊对话', '想怎么停就怎么停'), 'chat_screenshot');
});

test('来源分层：评论/聊天截图算 third_party，照片算 publisher', () => {
  assert.equal(classifyTextSource('chat_screenshot', '一张聊天截图'), 'third_party');
  assert.equal(classifyTextSource('comment_screenshot', '评论截图'), 'third_party');
  assert.equal(classifyTextSource('photo', '一辆理想 L6'), 'publisher');
});

test('content_hash 去重：同一张图只算一次证据', () => {
  const rec = { image_recognition_enabled: true, results: [
    { image_index: 0, content_hash: 'abc', caption: '理想 L6 斜停', ocr_text: '理想 L6' },
    { image_index: 1, content_hash: 'abc', caption: '理想 L6 斜停', ocr_text: '理想 L6' },
  ] };
  const n = normalizeImageRecognition(rec);
  assert.equal(n.count, 1);
});

test('状态机：显式关闭=disabled，无结果=empty', () => {
  assert.equal(normalizeImageRecognition({ image_recognition_enabled: false, results: [] }).status, 'disabled');
  assert.equal(normalizeImageRecognition({ image_recognition_enabled: true, results: [] }).status, 'empty');
});
