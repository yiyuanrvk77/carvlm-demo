// node --test test/textrules.test.mjs —— 四条「边界线」的正反例，样本取自第二批 36 条
import test from 'node:test';
import assert from 'node:assert/strict';
import { decideWithRules, memeStrength, commentSource, titleHasSubject, noFrameVerdict } from '../textrules.js';

// ① 梗词 / 梗句：18 vs 19
test('梗词：只挂「听曲识车」不判；完整梗句「小曲一响，理想登场」判可处置', () => {
  const c18 = { title: '依旧听曲识车 #交通安全 #理想进行曲', tags: ['理想进行曲'], frames: 16 };
  const c19 = { title: '小曲一响，理想登场 #理想进行曲', tags: ['理想进行曲'], frames: 17 };
  assert.equal(memeStrength(c18.title), 'keyword');
  assert.equal(decideWithRules(c18, null).verdict, '不可处置');
  assert.equal(memeStrength(c19.title), 'full');
  assert.equal(decideWithRules(c19, null).verdict, '可处置');
});

// ② 标签 / 标题：3 vs 5
test('只挂 #理想停车位 不成立；标题写「理想停车法」成立', () => {
  const c3 = { title: '欢迎你来南京，更希望希望你把素质一起带来 #理想停车位', tags: ['理想停车位'], frames: 12 };
  const c5 = { title: '依旧理想停车法', tags: [], frames: 2 };
  assert.equal(decideWithRules(c3, null).verdict, '不可处置');
  assert.equal(decideWithRules(c5, null).verdict, '可处置');
});

// ③ 评论 / 截图 / 转发：13 vs 27
test('发布者话术算表达；纯 //@ 转发链不算', () => {
  const c13 = { title: '理他们干嘛，想怎么停就怎么停', body: '理他们干嘛，想怎么停就怎么停', frames: 0 };
  const c27 = { title: '[捂嘴哭]//@海阔试车手:[摊手]//@拉方爱生活:刻板印象进一步加深//@三斤半凉白开：这个词都快…', body: '//@海阔试车手:[摊手]//@拉方爱生活:刻板印象进一步加深', frames: 0 };
  assert.equal(commentSource(c13.body), 'publisher');
  assert.equal(decideWithRules(c13, null).verdict, '可处置');
  assert.equal(commentSource(c27.body), 'quote_chain');
  assert.equal(decideWithRules(c27, null).verdict, '不可处置');
});

// ④ 没有画面：34 封面 OCR vs 35 文案
test('无画面：封面 OCR 有主体+事件可判；求助类文案不成立', () => {
  const c34 = { title: '#斗气车#路上那点事#文明出行#安全出行', tags: ['斗气车'], frames: 0,
    coverOcr: '北京开阳桥里 10:17 行车记录仪拍下…理想挑战比亚迪 比亚迪紧急迎战' };
  const c35 = { title: '理想车主该如何整治乱停车的邻居', frames: 0 };
  assert.equal(noFrameVerdict(c34).verdict, '可处置');
  assert.equal(decideWithRules(c34, null).basis, 'cover_ocr');
  assert.equal(decideWithRules(c35, null).verdict, '不可处置');
});

// 画面证据优先：有画面结论时不看文案
test('画面证据优先于文案', () => {
  const c = { title: '理他们干嘛', body: '理他们干嘛', frames: 10 };
  const frame = { verdict: '挂起', why: '只有主体，无违规动作' };
  assert.equal(decideWithRules(c, frame).basis, 'frame');
});

// 标题含主体词 + 场景词才算成立
test('标题归因：主体词与场景词都要有', () => {
  assert.equal(titleHasSubject('依旧理想停车法'), true);
  assert.equal(decideWithRules({ title: '依旧理想停车法', frames: 2 }, null).basis, 'title');
  assert.equal(decideWithRules({ title: '今天的天气不错', frames: 2 }, null).verdict, '挂起');
});
