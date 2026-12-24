# -*- coding: utf-8 -*-
"""提示词模板（"新分析策略"的模型侧口径）。

硬约束：
  1. 模板是静态的，不含任何用例数据（标题、摘要、子类型、标注结论）；
  2. 判定链只拼帧图、帧时间点、画面 OCR；标题绝不能进判定视觉提示词；
  3. 摘要链可以用标题/平台元数据，但必须标为 title_metadata / platform_metadata，
     不得伪装成画面证据；人工标题也不进判定规则。

模板改动请同步改 TEMPLATE_VERSION，报告里会记录版本号与 sha256，便于回溯。
"""
from __future__ import annotations

import hashlib

TEMPLATE_VERSION = "v1.5.1-20261221"

# 官方违规场景词表（平台 KG）。共享词表在审计时会被忽略——它不属于任何一条用例。
VIOLATION_ENUM = ("跨线斜停|占用双车位|堵出入口|占充电位|压盲道|停人行道或黄线区|"
                  "单行道或地库违停|加塞或别车|变道|逆行|压实线|other")

SYSTEM = (
    "你是画面事实抽取器，不是内容审核员。"
    "你只描述给定帧里肉眼可见的内容，不做违规定性，不评价作者动机。"
    "不确定的一律写 unknown，不要用常识补全，不要参考任何标题或平台信息。"
)

USER = """这是同一段视频的 {n} 帧，按时间顺序排列（第 1 帧最靠前）。
{frame_lines}

{ocr_block}{hint_block}{ignore_block}

请输出 JSON，字段如下：
{{
  "subject": {{"present": true|false|"unknown", "brand": "...", "brand_evidence": "读到车标/尾标的帧号或写 unknown",
               "subject_from": "hint|salient"}},
  "scene": "室内停车场|露天停车场|道路|其他|unknown",
  "facts": [{{"type": "{type_enum}",
             "subject": "target", "frames": [3, 4], "quote": "该行为的一句话事实"}}],
  "background": [{{"frame": 2, "text": "其他车辆只描述外观和位置，不做任何判定"}}],
  "geometry": {{"slot_lines_visible": true|false, "wheels_visible": true|false,
               "wheel_line": [{{"wheel": "左前|右前|左后|右后", "line": "车位分隔线|车位边线|通道线|消防通道|禁停区|黄色网格线|盲道|斑马线|停止线|实线|导流线",
                               "side": "线内|线上|线外", "frame": 3}}],
               "boundary_relation": "inside|crossing|unknown"}},
  "confidence": 0.0,
  "unknown_reasons": ["看不清的原因，逐条写"]
}}

规则：
- 画面里可能有多辆车。**只允许对目标主体输出违规事实**。
- 若给了「疑似主体」，优先以它为目标（subject_from=hint）；画面里找不到对应车辆，再按显著性选（subject_from=salient）。
- 疑似主体只用来决定看哪辆车，**不能作为违规判断依据**——违规仍必须有画面证据。
- 没给疑似主体时，目标主体 = 画面中最大、最清晰、出现帧数最多的那辆车。
- 其他车辆一律写进 background，只描述外观和位置，**不得给出任何违规判断**。不要因为它们看起来停得斜、贴着柱子就写违规。
- facts 里每条都必须 subject=target；出现 subject=background 的判定视为错误输出。
- frames 只能取 1 到 {n}，不能编造帧号。
- **违规类事实必须引用至少 2 个帧号**，且这两帧里都能看到同一行为。只有一帧"看起来像"，写 unknown，不要写进 facts。
- 只写帧里能看见的；看不见就 unknown，并在 unknown_reasons 里说明。
- **禁止否定性结论**：不要写“未超出/没有压线/未见违规/停放规范”这类无法证明的判断；
  看不到完整车位四角或车轮-标线接触点，就只能写 unknown，不能写“没有违规”。
- 一条 fact 的 frames 必须是**同一段连续帧**（相邻帧号差 ≤2）；这些帧可能来自多个时间段，跨段拼证据视为无效。
- **车轮-标线关系必须写进 geometry.wheel_line**：只写你**真的看到车轮与标线接触点**的条目，每个车轮每条线最多一条，必须带帧号。
  看不到接触点就写空数组 []，不要用车身形状推断；同一辆车不同帧看到同一关系，写两条即可（帧号不同）。
- 落在**禁停区域内部**（side=线内）也算占用，要如实记录：斑马线、消防通道、黄色网格线、禁停区、盲道——不要因为“在区域里面”就不写。
- **只有停放/静止的车辆才写“占用通道/人行道”这类事实**；正在行驶的车辆不要写占用，也不要因为“靠近路缘/贴近标线”就写占用。
- **静止车辆必须说明是否占用通行空间**：如果车身或车轮位于/压住通道、出入口、消防通道、人行道、斑马线、盲道、禁停区、黄色网格线，
  必须写一条 fact，明确说“占用/挡住/停在……内”，并给帧号；不许只写“停在路边/道路左侧”而省略这一层。
- 反过来，车辆正常停在划线车位内、未压线未占通道时，不要为了凑事实而写“占用”。
- side 只能用 线内/线上/线外；boundary_relation 必须与 wheel_line 一致：
  有任一条 线外 或 线上 → crossing；全部 线内 → inside；wheel_line 为空 → unknown。
- 主体品牌必须给出可读标识的帧号；只有车身形状一律 unknown。
- 最多 5 条 facts；同一事实只写一次，禁止逐帧重复，也禁止跨时间段重复：
  同一辆车、同一个行为在不同时间段再次出现时，只保留最能证明它的那一段（2–3 个连续帧号）。
- 这些帧可能来自 1–3 个不连续的时间段；不要因为"又看到一次"就再写一条。
- 每条 quote 不超过 40 字。
- **一条 fact 只写一个断言**。复合行为拆开：例如"变道"拆成"车身跨过车道线"+"车身位于两车道之间"，各写一条。
- **禁止因果与定性动词**：剐蹭、追尾、撞、别车、逼停、故意、责任、逃逸。这些是判断，不是观察。
  两车接触只能写"两车车身接触"，且必须有两帧能看到接触点；看不到就写进 unknowns。
- 每条 quote 必须能被**单帧**直接验证；跨帧才能成立的，拆成多条或写进 unknowns。
- type 只能用上面列出的词；拿不准就写 other，不要自造新词；不属于任何一类就不写这条。
- type 只能用上面列出的词。拿不准属于哪一类就写 other，不要自造新词；不属于任何一类就不写这条。"""



USER_COMPACT = """这是同一段视频的 {n} 帧（按时间顺序）。
{frame_lines}
{ocr_block}{hint_block}{ignore_block}
只输出 JSON：
{{
  "subject": {{"present": true|false|"unknown", "brand": "...", "brand_evidence": "帧号或 unknown", "subject_from": "hint|salient"}},
  "scene": "室内停车场|露天停车场|道路|其他|unknown",
  "facts": [{{"type": "{type_enum}", "subject": "target", "frames": [3,4], "quote": "一句话事实"}}],
  "background": [{{"frame": 2, "text": "其他车只写外观位置"}}],
  "geometry": {{"slot_lines_visible": true|false, "wheels_visible": true|false,
                "wheel_line": [{{"wheel": "左前|右前|左后|右后", "line": "车位分隔线|车位边线|通道线|消防通道|禁停区|黄色网格线|盲道|斑马线|停止线|实线|导流线", "side": "线内|线上|线外", "frame": 3}}],
                "boundary_relation": "inside|crossing|unknown"}},
  "confidence": 0.0,
  "unknown_reasons": ["看不清的原因"]
}}

规则：
1. 只对目标车写 facts；其他车写 background，不得判定。
2. 有「疑似主体」时优先它，仅用于选车，不作违规依据；没有就选最大最清晰的车。
3. frames 只能取 1–{n}；违规事实至少 2 帧，且同段（帧号差 ≤2）。
4. 只写看得见的；看不见写 unknown；禁止“未压线/没有违规/停放规范”这类否定结论。
5. wheel_line 只写真正看到车轮与标线接触的条目，必须带帧号；看不到写 []，不要用车形推断。
6. 静止车辆若位于通道/出入口/人行道/斑马线/盲道/禁停区/网格线，必须写一条“占用/挡住/停在…内”的事实；正常停在车位内不要写。
7. 行驶中不写占用；车道实线只有在变道/并线/越线时才写。
8. 一条 fact 一个断言，quote ≤40 字，最多 5 条，不重复；禁写剐蹭/追尾/别车/故意/责任等定性词。
9. type 只用枚举；拿不准写 other。
10. side 与 boundary_relation 必须一致：有线上/线外 → crossing，全線内 → inside，空 → unknown。"""



CHECKLIST_HINT = """

【逐类检查清单（必须先逐条回答，再写 facts）】
**输出必须是下面这个完整结构，check 字段不能省（放在最前面）：**
{{
  "check": {{"压线": true|false|"unknown", "占两个车位": true|false|"unknown",
             "堵通道": true|false|"unknown", "停人行道或黄线区": true|false|"unknown",
             "停禁停区": true|false|"unknown", "加塞或别车": true|false|"unknown",
             "逆行": true|false|"unknown", "闯红灯": true|false|"unknown"}},
  "subject": {{"present": true|false|"unknown", "brand": "...", "brand_evidence": "...", "subject_from": "hint|salient"}},
  "scene": "...",
  "facts": [{{"type": "...", "subject": "target", "frames": [3,4], "quote": "..."}}],
  "background": [...],
  "geometry": {{...}},
  "confidence": 0.0,
  "unknown_reasons": [...]
}}

对目标车按下面每一类分别回答 true / false / "unknown"：
{{
  "check": {{
    "压线": true|false|"unknown",
    "占两个车位": true|false|"unknown",
    "堵通道": true|false|"unknown",
    "停人行道或黄线区": true|false|"unknown",
    "停禁停区": true|false|"unknown",
    "加塞或别车": true|false|"unknown",
    "逆行": true|false|"unknown",
    "闯红灯": true|false|"unknown"
  }}
}}

每一类的判据（只看画面，不看标题）：
1. 压线：任一车轮压在或跨过车位线、车位分隔线、车道实线、导流线、黄线、斑马线、停止线上。
2. 占两个车位：**一辆车**跨占相邻两个车位（两辆车各停一位不算）。
3. 堵通道：静止车辆的车身或车轮占用/挡住通道、出入口、消防通道、地库行车通道、通行路面；露天停车场靠边停放不算。
4. 停人行道或黄线区：车身或车轮位于人行道、盲道、非机动车道、黄线区、路缘石上。
5. 停禁停区：停在禁停区、黄色网格线、充电车位（未充电）。
6. 加塞或别车：行驶中有强行并线、变道加塞、别车动作。
7. 逆行：逆向行驶或对向来车方向行驶。
8. 闯红灯：越过停止线通过路口。

要求：
- check 里回答 true 的类，**必须**在 facts 里写一条对应事实（带 ≥2 帧、同段连续帧）；
- 回答 false 的类不要写进 facts；
- 看不清的写 "unknown"，并在 unknown_reasons 里说明原因；
- check 只是核查清单，不能替代画面证据：没有证据时不许写 true。
"""



CHECK_FIELD = ('  "check": {"压线": true|false|"unknown", "占两个车位": true|false|"unknown", '
              '"堵通道": true|false|"unknown", "停人行道或黄线区": true|false|"unknown", '
              '"停禁停区": true|false|"unknown", "加塞或别车": true|false|"unknown", '
              '"逆行": true|false|"unknown", "闯红灯": true|false|"unknown"},\n')


def _inject_check_field(text: str) -> str:
    """把 check 字段插进 JSON schema 第一行——放在末尾模型会忽略。"""
    marker = '{\n  "subject":'
    if marker in text:
        return text.replace(marker, '{\n' + CHECK_FIELD + '  "subject":', 1)
    return text


def _hint_block(subject_hint: str) -> str:
    if not subject_hint:
        return ""
    return "\n疑似主体（仅用于确定看哪辆车，不能作为违规判断依据）：" + subject_hint + "\n"


def _ignore_block(text: str) -> str:
    if not text:
        return ""
    return "\n" + text + "\n"


DENSE_HINT = """

【信息量要求（严格按这个顺序）】
1. **先写违规事实**（最多 4 条，必须 2 帧且同段）：如果目标车存在压线、占用通道/人行道、跨车位、逆行、闯红灯等行为，
   必须先写出来，**不得因为要写描述而省略违规事实**；不确定是否违规的写进 unknown_reasons。
2. 写完之后，再补**描述类事实**（最多 3 条，subject=target，type=other，1 帧即可，只写看得见的现象）：
   目标车位置与朝向、周围车位占用/空置、地面标线类型、通道口/出入口位置、可读文字或编号。
3. 描述类事实不许写判断词（该不该处置、是否违规、责任），也不要重复同一条。
"""


def build_messages(frames, ocr_text: str = "", subject_hint: str = "", ignore_text: str = "",
                   compact: bool = False, dense: bool = False, checklist: bool = False) -> list:
    """frames: [(frame_no, time_s, image_data_url)]，ocr_text 来自画面 OCR。

    dense=True：追加「信息量要求」，让模型多写描述类事实（这是卢章提的"分析结果信息量不够"）。
    """
    frame_lines = "\n".join(
        f"- 第 {i + 1} 帧（frame={no}, t={t:.1f}s）" for i, (no, t, _) in enumerate(frames)
    )
    ocr_block = ""
    if ocr_text:
        ocr_block = "画面 OCR（来自像素，可能有错字）：\n" + ocr_text[:1200]
    text = (USER_COMPACT if compact else USER).format(n=len(frames), frame_lines=frame_lines, ocr_block=ocr_block,
                       hint_block=_hint_block(subject_hint), ignore_block=_ignore_block(ignore_text),
                       type_enum=VIOLATION_ENUM)
    if dense:
        text = text + DENSE_HINT
    if checklist:
        text = _inject_check_field(text) + CHECKLIST_HINT

    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})

    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": content},
    ]


def render_prompt_text(frames, ocr_text: str = "", subject_hint: str = "", ignore_text: str = "",
                      compact: bool = False, dense: bool = False) -> str:
    """把提示词渲染成纯文本，用于泄露审计和人工抽样（图片以占位符表示）。"""
    frame_lines = "\n".join(
        f"- 第 {i + 1} 帧（frame={no}, t={t:.1f}s）" for i, (no, t, _) in enumerate(frames)
    )
    ocr_block = ""
    if ocr_text:
        ocr_block = "画面 OCR（来自像素，可能有错字）：\n" + ocr_text[:1200]
    text = (USER_COMPACT if compact else USER).format(n=len(frames), frame_lines=frame_lines,
                                             ocr_block=ocr_block, hint_block=_hint_block(subject_hint),
                                             ignore_block=_ignore_block(ignore_text),
                                             type_enum=VIOLATION_ENUM)
    if dense:
        text = text + DENSE_HINT
    return SYSTEM + "\n\n" + text


def template_fingerprint() -> str:
    return hashlib.sha256((SYSTEM + USER).encode("utf-8")).hexdigest()[:16]

DESCRIBE_SYSTEM = """你是交通视频的画面记录员，不做任何违规判定。
只输出「看得见的现象」，供后续人工研判使用。严格输出 JSON。"""

DESCRIBE_USER = """这是同一段视频的 {n} 帧（按时间顺序）。
{frame_lines}
{hint_block}
请只描述画面，**不要判断是否违规**，输出 JSON：
{{"scene": "室内停车场|露天停车场|道路|其他|unknown",
  "facts": [{{"type": "other", "subject": "target", "frames": [1], "quote": "一句话现象描述"}}],
  "background": [{{"frame": 1, "text": "其他车/环境的描述"}}]}}

规则：
1. facts 只写**目标车**（有疑似主体就用它，否则选最大最清晰的车），每条 1 帧即可，最多 8 条。
2. 写什么：目标车的位置与朝向、周边车位是否被占用、地面标线类型（车位线/导向箭头/禁停线/斑马线/通道线）、
   通道口/出入口/坡道位置、能读出的文字或编号、车标或可辨认的品牌标识（有就写，没有就 unknown）。
3. 只写画面里能看见的；看不见就写 unknown，不得猜测。
4. 禁止任何判断词：违规、不该、规范、责任、该处置、疑似……只写现象。
5. 每条 quote ≤ 40 字，一条只写一个现象，禁止重复。
"""


def build_describe_messages(frames, subject_hint: str = "") -> list:
    """第二遍：只描述画面现象（补信息量，不参与判定）。"""
    frame_lines = "\n".join(
        f"- 第 {i + 1} 帧（frame={no}, t={t:.1f}s）" for i, (no, t, _) in enumerate(frames)
    )
    text = DESCRIBE_USER.format(n=len(frames), frame_lines=frame_lines,
                                hint_block=_hint_block(subject_hint))
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [
        {"role": "system", "content": DESCRIBE_SYSTEM},
        {"role": "user", "content": content},
    ]


SUMMARY_SYSTEM = """你是视频内容摘要员，不是违规审核员。
目标：让人读摘要约等于直接看视频。先说发生了什么，再说涉及哪些品牌/型号、在哪、
是否需要投诉或处置。不得把标题或平台标签伪装成画面证据，不得因为主体不是理想就省略描述。
严格输出 JSON。"""

SUMMARY_USER = """这是同一段内容的 {n} 个叙事帧（按时间顺序）。
{frame_lines}

画面 OCR（来自像素，可能有错字）：
{ocr_text}

音频转写/事件（时间戳来自平台，可以为空）：
{audio_text}

发布者标题（只是元数据，不是画面证据）：
{title_text}

平台元数据（发布时间/地点/账号等，可以为空）：
{platform_meta}

{hint_block}

请严格输出下面这个扁平 JSON（不要在槽位里再嵌 value/sources）：
{{"what_happened": "按时间顺序说清发生了什么；不写违规定性",
 "brands_models": "主体车、他车、门店、产品分别是什么品牌/型号；看不清写 unknown",
 "location": "道路/停车场/出入口/店铺/城市等",
 "disposition": "是否需要投诉或处置；只给建议，不替代规则判定",
 "sources": {{"what_happened": ["visual"], "brands_models": ["visual"], "location": ["visual"], "disposition": ["visual"]}},
 "machine_facts": [
  {{"slot": "what_happened", "text": "一条事实", "source": "visual", "frame": 1, "time_s": 0.0}}
 ],
 "human_summary": "给人读的自然语言摘要，不带帧号、不出现内部字段名"}}

规则：
1. 四槽位不能留空；画面确实没有的信息，value 写「画面未呈现」，sources 写 ["none"]，不要猜。
2. 标题中的信息可以用，但对应 fact 的 source 必须是 title_metadata，且 human_summary 要标「发布者写到」。
3. 品牌/型号要罗列画面里所有可辨认对象，不只目标车；看不清写 unknown，不要用车形猜。
4. 发生了什么要分时段叙述；有音频/OCR/标题补充时合并成一条时间线。
5. 机器事实必须带来源；视觉/OCR/音频事实尽量带 frame 或 time_s。人读摘要不得出现帧号、quote、JSON 字段名。
6. 不做违规结论、不判责任、不评价作者动机。"""


def build_summary_messages(frames, ocr_text: str = "", audio_text: str = "", title_text: str = "",
                           platform_meta: str = "", subject_hint: str = "") -> list:
    """摘要链：帧、OCR、音频、标题/平台元数据都进同一事实集，但来源分开标注。"""
    frame_lines = "\n".join(
        f"- 第 {i + 1} 帧（frame={no}, t={t:.1f}s）" for i, (no, t, _) in enumerate(frames)
    )
    text = SUMMARY_USER.format(
        n=len(frames), frame_lines=frame_lines,
        ocr_text=(ocr_text or "（无）")[:1600],
        audio_text=(audio_text or "（无）")[:1600],
        title_text=(title_text or "（无）")[:500],
        platform_meta=(platform_meta or "（无）")[:500],
        hint_block=_hint_block(subject_hint),
    )
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [
        {"role": "system", "content": SUMMARY_SYSTEM},
        {"role": "user", "content": content},
    ]


BRAND_SYSTEM = (
    "你是车标识别器。只看给定区域图，判断车辆品牌。"
    "读不到明确的商标、字样或专属标识就写 unknown，禁止根据车身形状、灯组轮廓猜测。"
)

BRAND_USER = """这是同一辆车不同区域的放大图，共 {n} 张。
只输出 JSON：{{"brand": "品牌或 unknown", "evidence": "在哪张图上看到了什么标识", "confidence": 0.0}}
读不到具体车标就写 unknown。"""


def build_brand_messages(crops) -> list:
    """crops: [(name, data_url)]"""
    content = [{"type": "text", "text": BRAND_USER.format(n=len(crops))}]
    for _, data_url in crops:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [
        {"role": "system", "content": BRAND_SYSTEM},
        {"role": "user", "content": content},
    ]


def render_brand_text(n: int) -> str:
    return BRAND_SYSTEM + "\n\n" + BRAND_USER.format(n=n)