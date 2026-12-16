// node --test test/rules.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { decide, compare, score, isStrong, badgeKind, verifyEvidence, shapeSuspect } from '../rules.js';
import { CASES } from '../data.js';

const byNo = Object.fromEntries(CASES.map(c => [c.no, c]));
const O = { strongGate: true, unknownBrand: true, evidence: true, viewpointCap: true };

test('强特征：贯穿式日行灯算，分体式大灯不算', () => {
  assert.equal(isStrong({ name: '车灯形态', value: '前脸配备贯穿式日间行车灯' }), true);
  assert.equal(isStrong({ name: '车灯形态', value: '狭长分体式前大灯' }), false);
  assert.equal(isStrong({ name: '尾标文字', value: '五菱宏光V' }), true);
  assert.equal(isStrong({ name: '尾标文字', value: '未见' }), false);
});

test('权重分级：尾标 5 > 灯组 3 > 轮毂 2 > 车身 1', () => {
  const s = score([
    { name: '尾标文字', value: '理想L7' },
    { name: '车灯形态', value: '贯穿式灯带' },
    { name: '轮毂样式', value: '多辐' },
    { name: '车身形态', value: '方正SUV' },
  ]);
  assert.equal(s.score, 11);
  assert.equal(s.strong, 2);
});

test('他牌/目标/清单外 三档', () => {
  assert.equal(badgeKind('五菱宏光V'), 'other');
  assert.equal(badgeKind('理想L9'), 'target');
  assert.equal(badgeKind('XYZQ'), 'unknown');
  assert.equal(badgeKind('none'), 'none');
});

test('强特征门槛：无强特征时只能挂起', () => {
  const c = { no: 1, kind: '车标·车型识别', expected: '可处置', frames: 3, framesSource: 'mediakit',
    veh: { badge: 'none', features: [
      { name: '车身形态', value: '方正SUV' }, { name: '侧窗线', value: '平直' }, { name: '隐藏门把手', value: '隐藏式' }] } };
  assert.equal(decide(c, O).verdict, '挂起');
  assert.equal(decide(c, { ...O, strongGate: false }).verdict, '可处置-疑似');
});

test('unknown_brand：清单外标识转人工，关掉后才按特征判', () => {
  const c = { no: 2, kind: '车标·车型识别', expected: '可处置', frames: 2, framesSource: 'mediakit',
    veh: { badge: 'XYZQ', features: [{ name: '尾标文字', value: 'XYZQ' }] } };
  assert.equal(decide(c, O).tier, 'unknown_brand');
  assert.equal(decide(c, { ...O, unknownBrand: false }).verdict, '可处置-疑似');
});

test('证据核验：帧号不存在 / 无实体词 都不通过', () => {
  assert.equal(verifyEvidence({ frame: 9, what: '车轮压白线' }, [1, 2]).ok, false);
  assert.equal(verifyEvidence({ frame: 2, what: '看不清' }, [1, 2]).ok, false);
  assert.equal(verifyEvidence({ frame: 2, what: '车轮压白线' }, [1, 2]).ok, true);
});

test('手持视角：置信封顶 0.5，只出嫌疑', () => {
  const c = byNo[99];
  assert.equal(decide(c, O).verdict, '挂起');
  assert.equal(decide(c, { ...O, viewpointCap: false }).verdict, '可处置-疑似');
});

test('真实案例回归：5/7 形态疑似、8 强特征疑似、22 可处置、21 挂起', () => {
  assert.equal(decide(byNo[5], O).tier, 'shape_suspect');
  assert.equal(decide(byNo[7], O).tier, 'shape_suspect');
  assert.equal(decide(byNo[8], O).verdict, '可处置-疑似');
  assert.equal(decide(byNo[22], O).verdict, '可处置');
  assert.equal(decide(byNo[21], O).verdict, '挂起');
});

test('关键帧类：没有对应通道，记未覆盖而不是硬判', () => {
  assert.equal(decide(byNo[27], O).verdict, '不可测');
  assert.equal(compare(byNo[27], decide(byNo[27], O)), '未覆盖');
});

test('汇总：默认口径下的分布（28 条含 1 条构造样本）', () => {
  const tally = { 一致: 0, 负向: 0, 仍错: 0, 挂起: 0, 未覆盖: 0 };
  for (const c of CASES) tally[compare(c, decide(c, O))]++;
  assert.deepEqual(tally, { 一致: 12, 负向: 2, 仍错: 1, 挂起: 6, 未覆盖: 7 });
});

test('数据脱敏：不含手机号 / 真实车牌 / 地址', () => {
  const raw = readFileSync(new URL('../data.js', import.meta.url), 'utf8');
  assert.doesNotMatch(raw, /1[3-9]\d{9}/);
  assert.doesNotMatch(raw, /泗白路/);
  assert.doesNotMatch(raw, /辽A|吉E/);
  assert.doesNotMatch(raw, /浪荡公子|剪梅/);
});

test('形态疑似档：4 项/7 分且 3/4 有区分度形态 → 疑似，不是确认', () => {
  const f = [
    { name: '车身形态', value: '中型SUV' },
    { name: '侧窗线', value: '平直贯穿式侧窗线' },
    { name: '轮毂样式', value: '大尺寸多辐式深色轮毂' },
    { name: '车灯形态', value: '狭长分体式前大灯' },
  ];
  const sh = shapeSuspect(f);
  assert.equal(sh.n, 4);
  assert.equal(sh.score, 7);
  assert.ok(sh.pattern_n >= 3);
  const c = { no: 5, kind: '车标·车型识别', expected: '可处置', frames: 2, framesSource: 'mediakit',
    veh: { badge: 'none', suspect: '不可判', features: f } };
  const d = decide(c, O);
  assert.equal(d.verdict, '可处置-疑似');
  assert.equal(d.tier, 'shape_suspect');
  assert.match(d.why, /不采信模型品牌结论/);
});

test('形态疑似档：弱特征不够（2 项）仍挂起', () => {
  const f = [
    { name: '车身形态', value: 'SUV' },
    { name: '侧窗线', value: '平直' },
  ];
  const c = { no: 4, kind: '车标·车型识别', expected: '可处置', frames: 2, framesSource: 'mediakit',
    veh: { badge: 'none', suspect: '不可判', features: f } };
  assert.equal(decide(c, O).verdict, '挂起');
});
