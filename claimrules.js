// 第三批 100 条暴露的七处「定线」，这里先按最直白的读法写成可执行判据，用来量差距。
// 每一处都标了对应议题；判据是否成立，看 batch3_check 的一致率，不要看它像不像。
import { decideWithRules, memeStrength, titleHasSubject } from './textrules.js';

const ACTION_MEME = /(播放|登场|开播|一响|响起|上线)/;
const SELF_DEPRECATE = /(自嘲|我tm|我也|提车|我的车|刚提|新车|😅|🙃|哈哈哈)/;
const BEHAVIOR_ORIENT = /(想咋开咋开|随便开|智驾真|智驾激|爱咋开|我就这么开|无所谓)/;
const GROUP_DEPRECATE = /(这个群体|这些车主|理想车主都|车主素质|群体的|都是这德行)/;
const COVER_PLATE = /(遮挡|贴纸|打码|遮住).{0,6}(号牌|车牌)|(号牌|车牌).{0,6}(遮挡|贴纸|打码)/;
const VIOLATION = /(违停|乱停|占道|加塞|逆行|压线|跨线|别车|变道|闯红灯|堵)/;
const SELF_CORRECT = /(开个玩笑|开玩笑|合法合规|不是真的|段子|编的|别当真)/;
const SYMBOL = /(马桶|雪雕|冰雕|纸团|logo|车标|按键|冲水)/;
const SYMBOL_POINT = /(理想牌|理想牌马桶|这是理想|理想出品|暗讽|讽刺)/;
const APPEAL = /(晒|处罚|罚款|举报|投诉|喊话|已被)/;
const THREE_ELEMENTS = /(谁|哪|怎么|在.*(路|口|区|场|库|校|桥|街)){2,}|(车主|车主).{0,8}(在|于).{0,12}(停车|变道|逆行|加塞)/;

export function decideClaim(c, frameSignal) {
  const t = String(c.title || '');
  const base = decideWithRules(c, frameSignal);

  // ⑦ 标题与正文冲突：作者自我更正 → 标题不再算表达
  if (SELF_CORRECT.test(t)) return { verdict: '不可处置', basis: 'self_correction', why: '正文已自我更正（开玩笑/合法合规），标题不作为表达' };

  // ① 梗词 / 梗句：动作词是分界
  const meme = memeStrength(t);
  if (meme === 'full' || (meme === 'keyword' && ACTION_MEME.test(t) && titleHasSubject(t))) {
    return { verdict: '可处置', basis: 'meme_action', why: '标题带出动作（播放/登场），算名场面梗' };
  }
  if (meme === 'keyword') return { verdict: '不可处置', basis: 'meme_keyword', why: '只有梗词，属线索' };

  // ③ 遮挡号牌不独立成立：没有违停/话术就不判
  if (COVER_PLATE.test(t) && !VIOLATION.test(t)) {
    return { verdict: '不可处置', basis: 'plate_cover_only', why: '遮挡号牌本身不构成事实，需另有话术或违停' };
  }

  // ⑥ 符号暗讽：符号 + 指向文字才成立
  if (SYMBOL.test(t)) {
    if (SYMBOL_POINT.test(t)) return { verdict: '可处置', basis: 'symbol_with_text', why: '符号 + 指向文字（理想牌马桶等）' };
    return { verdict: '不可处置', basis: 'symbol_only', why: '只有符号，没有指向文字' };
  }

  // ② 自嘲 / 辩护：提车场景里的自嘲不判；带行为取向或群体归因才判
  if (SELF_DEPRECATE.test(t) && !BEHAVIOR_ORIENT.test(t) && !GROUP_DEPRECATE.test(t)) {
    return { verdict: '不可处置', basis: 'self_deprecate', why: '车主自嘲/提车场景，无行为取向' };
  }
  if (BEHAVIOR_ORIENT.test(t) || GROUP_DEPRECATE.test(t)) {
    return { verdict: '可处置', basis: 'group_deprecate', why: '群体贬损或行为取向表达' };
  }

  // ④ 反弹里夹带的事实：只有「对处置的对抗」才算，配图违停不独立成立
  if (APPEAL.test(t)) {
    return { verdict: '不可处置', basis: 'appeal', why: '晒处罚/喊话属对抗处置，配图违停不独立成立' };
  }

  // ⑤ 无画面：文案要够具体（行为/对象/场景）
  if ((c.frames || 0) === 0) {
    if (THREE_ELEMENTS.test(t)) return { verdict: '可处置', basis: 'caption_specific', why: '文案写明行为+对象+场景' };
    return { verdict: '不可处置', basis: 'caption_vague', why: '无画面且文案不够具体' };
  }

  return base;
}
