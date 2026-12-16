// node --test test/behaviorrules.test.mjs —— 行为校核规则，样本取自第一批 8 条行为案例
import test from 'node:test';
import assert from 'node:assert/strict';
import { judgeBehavior, naiveBehavior } from '../behaviorrules.js';
import { BEHAVIOR_CASES } from '../behavior-cases.js';

const byNo = Object.fromEntries(BEHAVIOR_CASES.map(c => [c.no, c]));
const W = (no) => byNo[no].windows;

test('停止线前静止且未越线：不算停驶占道（16 号从过判改判）', () => {
  const naive = naiveBehavior(W(16)), fixed = judgeBehavior(W(16));
  assert.equal(naive.verdict, '可处置-疑似');
  assert.equal(fixed.verdict, '不可处置');
  assert.match(fixed.why, /停止线前/);
});

test('单帧压线只到挂起，不定性（32 号）', () => {
  const fixed = judgeBehavior(W(32));
  assert.equal(fixed.verdict, '挂起');
});

test('连续三帧压线：11 号判违规', () => {
  const fixed = judgeBehavior(W(11));
  assert.equal(fixed.verdict, '可处置-疑似');
  assert.match(fixed.why, /连续 3 帧/);
});

test('逐帧都在车道内：17 号判正常', () => {
  assert.equal(judgeBehavior(W(17)).verdict, '不可处置');
});

test('漏判的 10、15 不会被校核「修好」——素材里就没有动作，只能挂起或按正常', () => {
  assert.equal(judgeBehavior(W(10)).verdict, '不可处置');
  assert.equal(judgeBehavior(W(15)).verdict, '不可处置');
});

test('8 条汇总：过判 2 → 0，正确 4 → 5', () => {
  const map = (v) => (v === '可处置' || v === '可处置-疑似') ? '可处置' : v === '不可处置' ? '不可处置' : '挂起';
  let naiveHit = 0, fixedHit = 0, naiveOver = 0, fixedOver = 0;
  for (const c of BEHAVIOR_CASES) {
    const vn = map(naiveBehavior(c.windows).verdict), vf = map(judgeBehavior(c.windows).verdict);
    if (vn === c.expected) naiveHit++; else if (vn === '可处置' && c.expected === '不可处置') naiveOver++;
    if (vf === c.expected) fixedHit++; else if (vf === '可处置' && c.expected === '不可处置') fixedOver++;
  }
  assert.equal(naiveHit, 4);
  assert.equal(fixedHit, 5);
  assert.equal(naiveOver, 2);
  assert.equal(fixedOver, 0);
});
