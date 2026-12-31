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

TEMPLATE_VERSION = "v1.6.1-20261230-target-brand"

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

{ocr_block}{hint_block}{ignore_block}{target_block}{target_block}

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


def _target_block(target_brand: str) -> str:
    brand = str(target_brand or "").strip()
    if not brand:
        return ""
    return ("\n【任务目标品牌】\n"
            "本次分析目标品牌固定为：%s。\n"
            "- 目标主体必须有可读品牌/车标证据，且能被判定为%s；\n"
            "- 画面中找不到可辨识的%s车辆时，不得把最大、最清晰或最显著的其他品牌车辆当作目标；\n"
            "- 其他品牌车辆只能写进 background，不得写针对它们的违规事实。\n" % (brand, brand, brand))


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
                   compact: bool = False, dense: bool = False, checklist: bool = False,
                   target_brand: str = "") -> list:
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
                       target_block=_target_block(target_brand), type_enum=VIOLATION_ENUM)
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
                      compact: bool = False, dense: bool = False, target_brand: str = "") -> str:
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
                                             target_block=_target_block(target_brand),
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

多源证据（每条已带 source + frame/time；title/platform 只作元数据/线索，不得伪装成视觉事实）：
{evidence_block}

{hint_block}{target_block}

请严格输出下面这个扁平 JSON（不要在槽位里再嵌 value/sources）：
{{"what_happened": "按时间顺序说清发生了什么；不写违规定性",
 "brands_models": "主体车、他车、门店、产品分别是什么品牌/型号；看不清写 unknown",
 "location": "道路/停车场/出入口/店铺/城市等",
 "disposition": "是否需要投诉或处置；只给建议，不替代规则判定",
 "sources": {{"what_happened": ["visual"], "brands_models": ["visual"], "location": ["visual"], "disposition": ["visual"]}},
 "machine_facts": [
  {{"slot": "what_happened", "text": "一条事实", "source": "visual", "frame": 1, "time_s": 0.0}}
 ],
 "human_summary": "给人读的自然语言摘要，不带帧号、不出现内部字段名；必须包含事件、品牌（含 metadata 声称）、地点（含 metadata 地点）和处置/复核结论"}}

规则：
1. 四槽位不能留空；画面确实没有的信息，value 写「画面未呈现」，sources 写 ["none"]，不要猜。
2. 标题中的信息可以用，但对应 fact 的 source 必须是 title_metadata，且 human_summary 要标「发布者写到」。
3. 品牌/型号要罗列画面里所有可辨认对象，不只目标车；看不清写 unknown，不要用车形猜。
4. 发生了什么要分时段叙述；有音频/OCR/标题补充时合并成一条时间线。
5. 机器事实必须带来源；视觉/OCR/音频事实尽量带 frame 或 time_s。人读摘要不得出现帧号、quote、JSON 字段名。
6. 不做违规结论、不判责任、不评价作者动机。
7. 标题/平台元数据里的品牌、地点、事件必须保留：若画面不能确认，写“画面无法确认；发布者标题/平台称……”，并在 sources 中标 title_metadata 或 platform_metadata。
8. brands_models 要分开写“画面可见的品牌证据”和“标题/平台声称的品牌”，不能因为画面看不清就把标题里的品牌信息全部丢掉，也不能把标题标签当成车标证据。
9. location 要先写画面可见场景，再写标题/平台可提供的地理信息；后者只能标 metadata。
10. what_happened 可以使用 visual/ocr/asr 的事实；平台 analysis.facts/scenes 只能作为线索，必须写成“平台线索称”，不能伪装成视觉观察。
11. 多源证据中的内部标记（如【细判 L1 候选】）不得出现在输出中。
12. human_summary 必须同时覆盖四槽的关键信息：发生了什么、品牌型号（区分画面可见与标题/平台声称）、地点（区分画面场景与 metadata 地点）、是否需处置/复核。不能只在 brands_models 或 location 槽里保留品牌和地点，而把它们从人读摘要里省略。"""


def build_summary_messages(frames, ocr_text: str = "", audio_text: str = "", title_text: str = "",
                           platform_meta: str = "", subject_hint: str = "",
                           evidence_block: str = "", dense: bool = False,
                           target_brand: str = "") -> list:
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
        evidence_block=(evidence_block or "（无）")[:12000],
        hint_block=_hint_block(subject_hint),
        target_block=_target_block(target_brand),
    )
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [
        {"role": "system", "content": SUMMARY_SYSTEM},
        {"role": "user", "content": content},
    ]


DENSE_SUMMARY_HINT = """

【信息密度硬要求（摘要主指标）】

1. `human_summary` 目标 600–1000 个中文字符，不要用空泛总结凑字数。
2. 按时间顺序至少写 4 个阶段：起始场景、关键目标出现/变化、交互或经过、结束状态。
3. 至少覆盖：目标主体、可见车辆/人物/物体、画面品牌证据、标题/平台声称品牌、画面地点和 metadata 地点、处置/复核线索。
4. 品牌必须带状态：已确认 / 疑似 / 无法辨认；`疑似` 要有可见依据，并明确“未经确认”。
5. 平台 `ai_summary`、`analysis.facts/scenes/event_timeline` 只能写成“平台线索称/平台摘要称”，不得伪装成视觉观察。
6. OCR/ASR 只保留能解释事件、主体、地点或风险的原文事实；不要把噪声逐字堆进摘要。
7. 禁止“无违规、未发现违规、不构成违规、无需处置”等否定性法律结论；改为“现有证据不足以确认违规，需人工复核/补充何种证据”。
8. 信息按“画面事实 → metadata 声称 → 平台线索 → 不确定性 → 复核建议”组织，来源清楚，不因保守而删掉高价值事实。
"""


V11_TEMPLATE_VERSION = "v1.9.0-20261230-brand-asr-len"

V11_SYSTEM = """你是视频内容分析员，不是审核员。
你的任务是让人读完摘要就像完整看过视频：按时间说清谁出现、做了什么、状态怎么变化、
画面和 metadata 各提供了什么依据、哪些只是疑似。关键事实必须用“帧N（X.Xs）”标注实际证据帧。
不得用标题或平台标签伪造画面事实，不得给出“无违规/无需处置”等越权结论。
严格输出 JSON。"""

V11_SUMMARY_USER = """这是同一段视频的 {n} 个叙事帧（按时间顺序；帧号和时间来自平台实际返回，必须用于关键事实引用）。

【v11 时序证据包】
{event_pack}

【MaaS 平台 ai_summary（只能当线索，不能直接抄结论）】
{platform_summary}

【硬要求】
1. human_summary 目标 800–1200 个中文字符；短于 650 字视为未完成。不要靠空话凑长度，每一句至少包含一个对象、动作、状态、时间或证据依据。
2. 按时间顺序至少写 5 个阶段；证据包里有 scenes/event_timeline 时，优先按真实场景边界组织：起始场景 → 关键目标出现 → 动作/状态变化 → 拍摄车驶过或交互 → 结束状态。
3. 信息密度至少包含：
   - 1 个主目标及其跨帧状态；
   - 画面中其他车辆/人物/关键环境元素（有则写）；
   - 品牌证据：已确认 / 疑似 / 无法辨认；疑似必须写可见依据，并明确“未经确认”；
   - 标题/平台声称的品牌和地点必须保留，但标成“发布者标题称/平台线索称”；
   - 地点要先写画面可见场景，再写 metadata/IP 地点；
   - 可核验证据：车标、尾标、车牌、转向灯、刹车灯、车位线、禁停标识、积雪/路肩/花坛等。
4. 允许写“疑似”，但只能作为候选：格式示例——“画面中的深色大型 SUV 具备方正车身和贯穿式尾灯等外观特征，结合发布者标题/话题标签，疑似为理想 L 系列；但车标、尾标和车牌均不可辨认，该品牌判断未经确认，不能据此自动处置。”不要把“疑似”写成“确认是”。
5. 只描述视频/图文里可见的内容和明确的不确定性；严禁出现：无违规、未发现违规、未见违规、不构成违规/违停、无需处置、无需投诉、暂无需、未发现压线、无可见压线、未占用、停放规范。不要为了凑长度写“现有画面不足/需人工复核/需结合禁停标识和车位线”等模板免责句；证据不足只写具体缺什么可见信息，或直接省略。
6. 平台 ai_summary、analysis/scenes/event_timeline 只能写成“平台线索称/平台摘要称”，不得伪装成视觉观察。平台视觉字段里若夹带否定性违规结论，只提取对象、动作、场景，禁止引用其结论。
6.1 `platform_voiceprint` 只作指定人物/BGM 二值辅助：命中不等于 ASR，不写“说了什么”；pending review 只能写成待复核辅助线索。
6.2 `platform_kg_alias/platform_kg_entity` 只作内部实体消歧：可用来判断标题标签指向哪个品牌/车型，但禁止输出 knowledge graph 的 background、caution、黑称、贬损原文，也不得把 KG 命中写成画面品牌确认。必要时只写“平台知识图谱线索称……”。
7. 跨帧轨迹（YOLO）只能描述“画面内框位/面积变化”，必须说明镜头自身在移动，不能仅凭框位判断车辆在物理世界静止或行驶；物理状态必须来自逐帧视觉观察。
8. human_summary 的关键事实必须用“帧N（X.Xs）”标注证据，例如“帧2（1.2s）灰色轿跑仍停在原地”。N 必须是【帧清单】中的实际帧号，X.X 必须是该帧时间（可四舍五入到一位小数，误差不超过 0.5 秒）。证据包里 platform_event/timeline 出现的其他 frame 字段如果没有同时出现在【帧清单】，不得引用。可连续写多个单帧引用，但禁止写“第 N 帧”“帧2–3”“frame_index”“quote”或 JSON 字段名。不是每句话都加，只在事件、状态变化、品牌证据、OCR/ASR 等可核验事实上加，保持阅读连贯。
9. 四槽之间的信息不要互相省略；human_summary 必须把四槽关键信息全部整合进去。
10. human_summary 只呈现视频/图文内容和可见不确定性；工程参数、镜头覆盖、质量门、帧完整性、处置分层、人工复核建议都不写进 human_summary，保留在独立系统字段和页面证据区。
11. 品牌硬规则：只有帧级车标/尾标/字标/铭牌/LOGO 事实才可写“确认为 X”；只有外观特征（造型、灯带、涂装、内饰、中控界面）时只能写“疑似 X（依据：外观特征），车标不可辨识、品牌未经确认”，且必须带帧；只有标题/话题/口播/平台线索，或证据包里没有该品牌带帧的视觉/OCR 事实时，human_summary 不得出现该品牌名，只写外观（颜色 + 车身型式 + 数量 + 动作），确需交代来源写成“发布者标题标注#X，画面未见该品牌车辆”。
12. 地名/路名：只引用 OCR（carocr）实读到或画面里直接可读的地名，最多 3 个；不得把平台 scene 线索里的地名清单当成 OCR 事实逐条罗列；超过 3 个只保留最能定位的 2–3 个。
13. 口播 ASR：证据包里有 asr 事实时，human_summary 必须至少引用 1 条（原文或转述），带时间；不能只提“#话题标签”。没有 asr 事实就不写口播。
14. 长度与去重：目标 850–1050 字，硬上限 1200；同一事实、同一帧、同一句式不得重复出现；车牌、路名、品牌证据各写一次即可，不要堆同义形容词。
15. 引用排版：帧引用前必须有标点或空格与正文分开（如“，帧2（1.2s）”），不能写成“行驶帧10（10.67s）”；每条事实最多带 2 个引用。
16. 只输出 JSON，不要 markdown。

输出结构：
{{
 "timeline_narrative": [
  {{"stage": "起始/目标出现/状态变化/经过/结束", "time": "自然语言时间", "fact": "一句可核验事实", "sources": ["visual"]}}
 ],
 "uncertainties": ["疑似/不可辨认/来源冲突"],
 "evidence_gaps": ["还缺什么才能复核"],
 "what_happened": "按时间顺序的高密度事实叙述",
 "brands_models": "画面可见品牌证据；标题/平台声称品牌；品牌状态与依据",
 "location": "画面可见地点；标题/IP/metadata 地点",
 "disposition": "只写与处置相关的可见事实；不写无违规/无需处置等法律结论，也不写模板免责句",
 "sources": {{"what_happened": ["visual"], "brands_models": ["visual", "title_metadata"], "location": ["visual", "title_metadata"], "disposition": ["visual", "platform_metadata"]}},
 "machine_facts": [
  {{"slot": "what_happened", "text": "一条事实", "source": "visual", "frame": 1, "time_s": 0.0}}
 ],
 "human_summary": "给人读的高密度完整摘要"
}}"""

V11_TEMPLATE_VERSION_V20 = "v2.0.0-20261230-contract"

V11_CONTRACT_BLOCK = """
17. 证据来源必须分清：证据包中标注 platform_scene/platform_violation/平台线索 的内容，只能写成“平台线索称……”，不得写成视觉事实；只有 visual/ocr/asr 事实可以直接陈述。
18. 主体绑定：跨位、占用、斜停、品牌、车牌类断言必须带 帧引用 或 车位编号 或 相对位置（左/右/立柱/相邻/通道）之一；绑定不上就写“无法区分，需人工看视频”，禁止猜哪台车。
19. 冲突弃权：平台线索把同类违规指向多台车，或同一车出现“跨位/未跨位”矛盾时，一律写“无法区分/需人工看视频”，不得选边下结论。
20. 禁止否定式结论：不得写“未超出/未越过/未违规/未占用/不构成”等；无法确认时写“无法确认是否……”，并说明缺什么可见信息。
21. 多车同色场景：先用 车位编号/立柱/相对位置 把主体绑定，再写品牌与状态；同一段话里不得混指两台车。

"""
V11_SUMMARY_USER_V20 = V11_SUMMARY_USER.replace("输出结构：", V11_CONTRACT_BLOCK + "输出结构：")


def build_v11_summary_messages_v20(frames, event_pack_text: str, platform_summary: str = "", extra_images=None) -> list:
    frame_lines = "\n".join("- 帧%s（%.2fs）" % (no, t) for no, t, _ in frames)
    text = V11_SUMMARY_USER_V20.format(n=len(frames), event_pack=event_pack_text[:30000],
                                       platform_summary=(platform_summary or "（无）")[:5000])
    text = text.replace("【v11 时序证据包】", "【帧清单】\n" + frame_lines + "\n\n【v11 时序证据包】")
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    for item in extra_images or []:
        label, data_url = item
        content.append({"type": "text", "text": "[主体裁剪核对图] " + str(label)})
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [{"role": "system", "content": V11_SYSTEM}, {"role": "user", "content": content}]


V11_TEMPLATE_VERSION_V21 = "v2.1.0-20261230-contract-coverage"


def strip_local_paths(text):
    """提示词里不要带本地绝对路径/用例目录（会泄露 case id 和目录结构）。"""
    import re as _re
    s = str(text or "")
    s = _re.sub(r"[A-Za-z]:\\[^\s\"']+", lambda m: m.group(0).replace("\\", "/").split("/")[-1], s)
    s = _re.sub(r"(?:^|\s)(?:eval|results|frames)/[^\s\"']+", lambda m: " " + m.group(0).strip().replace("\\", "/").split("/")[-1], s)
    s = _re.sub(r"(?:^|\s)results_[A-Za-z0-9_]+/", " ", s)
    s = _re.sub(r"[^\s\"]*results_sum45[^\s\"]*", lambda m: _re.split(r"[\\/]+", m.group(0))[-1], s)
    s = _re.sub(r"[^\s\"]*subject_crop[^\s\"]*", lambda m: _re.split(r"[\\/]+", m.group(0))[-1], s)
    return s

V11_COVERAGE_BLOCK = """
22. 必含覆盖：证据包/必含事实里列出、且能在画面或可用证据里找到的对象、车牌、车位号、道路/地点、品牌状态词，必须在 human_summary 里出现至少一次；宁可多写一句可核验事实，不要为了简洁省略。
23. 疑似品牌：brand_candidates 中 status=suspected 的品牌，摘要里若出现必须写“疑似X（依据：…），未经确认”；画面没有车标/尾标证据时写“平台线索称其为X，画面未见车标/尾标，品牌未经确认”，既不能只删品牌名，也不能裸写“X品牌SUV”。
24. 长度 850–1050 字，信息密度优先，不要用套话凑长度；帧引用仍要保留。

"""
V11_SUMMARY_USER_V21 = V11_SUMMARY_USER_V20.replace("输出结构：", V11_COVERAGE_BLOCK + "输出结构：")


def build_v11_summary_messages_v21(frames, event_pack_text: str, platform_summary: str = "", extra_images=None) -> list:
    frame_lines = "\n".join("- 帧%s（%.2fs）" % (no, t) for no, t, _ in frames)
    text = V11_SUMMARY_USER_V21.format(n=len(frames), event_pack=strip_local_paths(event_pack_text)[:30000],
                                       platform_summary=(platform_summary or "（无）")[:5000])
    text = text.replace("【v11 时序证据包】", "【帧清单】\n" + frame_lines + "\n\n【v11 时序证据包】")
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    for item in extra_images or []:
        label, data_url = item
        content.append({"type": "text", "text": "[主体裁剪核对图] " + str(label)})
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [{"role": "system", "content": V11_SYSTEM}, {"role": "user", "content": content}]


PAIR_NOTE_V21 = (
    "A2 成对说明：主体 crop 只用于核对号牌/车位号/车标与车轮-车位线细节；"
    "主体身份、跨帧变化和相邻车关系仍以同帧全景及全景序列为准。"
    "每张 crop 紧跟在同帧全景之后，不得把 crop 当作独立帧或独立证据。"
)


def build_v11_summary_messages_v21_paired(frames, event_pack_text: str, platform_summary: str = "", pairs=None) -> list:
    """A2 B 臂：全景与主体 crop 交错成对；每张 crop 必须紧跟同帧全景。"""
    pair_list = []
    for p in pairs or []:
        if isinstance(p, dict):
            pair_list.append((p.get("frame_no"), p.get("label") or "", p.get("data_url") or ""))
        else:
            no, label, data_url = p
            pair_list.append((no, label, data_url))
    frame_nos = [no for no, _t, _u in frames]
    for no, _label, _url in pair_list:
        if no not in frame_nos:
            raise ValueError("pair crop frame %s has no matching panorama" % no)
    frame_lines = "\n".join("- 帧%s（%.2fs）" % (no, ts) for no, ts, _ in frames)
    text = V11_SUMMARY_USER_V21.format(
        n=len(frames),
        event_pack=strip_local_paths(event_pack_text)[:30000],
        platform_summary=(platform_summary or "（无）")[:5000],
    )
    text = text.replace(
        "【v11 时序证据包】",
        "【帧清单】\n" + frame_lines + "\n\n【成对裁剪说明】\n" + PAIR_NOTE_V21 + "\n\n【v11 时序证据包】",
    )
    content = [{"type": "text", "text": text}]
    by_frame = {}
    for no, label, data_url in pair_list:
        by_frame.setdefault(no, []).append((label, data_url))
    for no, ts, data_url in frames:
        content.append({"type": "text", "text": "[全景] 帧%s（%.2fs）" % (no, ts)})
        content.append({"type": "image_url", "image_url": {"url": data_url}})
        for label, crop_url in by_frame.get(no, []):
            content.append({"type": "text", "text": "[主体crop｜与上一张全景成帧%s成对] %s" % (no, label)})
            content.append({"type": "image_url", "image_url": {"url": crop_url}})
    return [{"role": "system", "content": V11_SYSTEM}, {"role": "user", "content": content}]

V11_REPAIR_USER = """下面是一版 v11 摘要草稿，但没有通过确定性质检。请依据证据包重写，不要补造新事实。

【质检错误】
{errors}

【证据包】
{event_pack}

【草稿 JSON】
{draft}

【重写要求】
- 品牌：无帧级车标/字标事实的品牌名一律删掉，只写外观；路名最多 3 个且只用 OCR 实读到的；有 asr 事实必须写 1 条口播；长度 850–1050 字，不重复同一事实；帧引用前留标点，不要粘连正文；
- 修复所有质检错误；
- human_summary 必须 800–1200 个中文字符、至少 5 个时间阶段；
- 必须保留所有 required_terms 中能在证据包找到的事实，并区分画面观察、标题/平台声称、疑似候选；
- human_summary 只写内容事实和可见不确定性，不写工程核验、证据缺口或人工复核模板句；
- 关键事实必须用实际存在的“帧N（X.Xs）”标注，帧号和时间只能来自【帧清单】，不得引用证据包里未入选的其他 frame 字段，不得编造；
- 严禁无违规/未发现违规/不构成违停/无需处置/暂无需/未发现压线/无可见压线/未占用/停放规范；
- 疑似品牌必须带可见依据和“未经确认”；
- 只输出与初稿相同结构的 JSON。"""


def build_v11_summary_messages(frames, event_pack_text: str, platform_summary: str = "", extra_images=None) -> list:
    frame_lines = "\n".join(f"- 帧{no}（{t:.2f}s）" for no, t, _ in frames)
    text = V11_SUMMARY_USER.format(n=len(frames), event_pack=event_pack_text[:30000],
                                   platform_summary=(platform_summary or "（无）")[:5000])
    # 把帧清单补在证据包前面，图像按同一顺序附后。
    text = text.replace("【v11 时序证据包】", "【帧清单】\n" + frame_lines + "\n\n【v11 时序证据包】")
    content = [{"type": "text", "text": text}]
    for _, _, data_url in frames:
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    for item in extra_images or []:
        label, data_url = item
        content.append({"type": "text", "text": "[主体裁剪核对图] " + str(label)})
        content.append({"type": "image_url", "image_url": {"url": data_url}})
    return [{"role": "system", "content": V11_SYSTEM}, {"role": "user", "content": content}]


def build_v11_repair_messages(draft: dict, event_pack_text: str, errors: list) -> list:
    import json
    text = V11_REPAIR_USER.format(errors="\n".join("- " + str(x) for x in errors),
                                  event_pack=event_pack_text[:30000],
                                  draft=json.dumps(draft, ensure_ascii=False)[:20000])
    return [{"role": "system", "content": V11_SYSTEM}, {"role": "user", "content": text}]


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