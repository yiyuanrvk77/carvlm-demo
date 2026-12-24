# -*- coding: utf-8 -*-
"""现象 → 违规类型：模型只描述画面，这一层负责把“事实”升级成“违规”。

为什么单独一层：28 条标注里 7 条“说偏”，模型描述的是可见现象（车身不平行、
停在车道内），人工要的是违规类型（占两个车位、压线）。让模型直接下结论会弃权，
让规则做映射才可控。

原则：
  1. 只对 subject=target 的事实判定；background 一律不判；
  2. 否定性表述（“未超出/未见/正常”）一律不算违规——模型证明不了“没有”；
  3. 违规必须有 >=2 帧；帧号必须落在同一连续段（差 <=2）；
  4. 同类型只保留一条（取证据最强的）。
"""
from __future__ import annotations

import os

# 业务判定层的目标品牌。分析层全品牌通用；只有“下违规结论”这一步按客户配置。
TARGET_BRAND = os.environ.get("CARVLM_TARGET_BRAND", "理想").strip() or "理想"

NEG = ("未超出", "没有超出", "未压线", "没有压线", "未占用", "没有占用",
       "未见", "未发现", "不存在", "无违规", "没有违规", "正常停放", "停放规范",
       "未越线", "没有越线", "未跨", "没有跨")

SLOT = ("两个车位", "两个停车位", "跨位", "双位", "占用两个", "占了两个", "两个相邻车位")
# 模型写“跨越多条车位标线/横跨多条线”时句子里不一定出现“两个车位”，但语义就是跨位
SLOT_SPAN = ("跨越多条", "横跨多条", "多条车位标线", "多个车位标线", "跨过多条")

# 堵通道的“落点”证据：出入口/安全出口/消防，或明确的占用、斜横停描述。
# 只有泛泛的“停在通道区域内”时，单帧不足以判（b5-41 就是这种误报）。
PASS_ANCHOR = ("出入口", "安全出口", "消防", "门洞", "大门", "闸口", "道闸",
               "斜停", "斜向停", "横停", "横向停", "骑跨", "占用", "占据",
               "堵住", "堵死", "堵塞", "挡住")
# 斑马线“线上”只有在停车语境才算违规；有这些词说明是在通过（b5-49 误报）
DRIVING_TEXT = ("变道", "并线", "并入", "驶入", "行驶", "通过", "穿过", "加塞", "向前")
# 路肩/路缘/绿化带：人工也算“停人行道或黄线区”，但必须是压上去/进入，不是“紧邻”
SHOULDER = ("路肩", "路缘", "绿化带", "花坛", "草坪", "隔离带")
SHOULDER_ON = ("处于", "进入", "压上", "压在", "位于", "停上", "开上")
SHOULDER_NEAR = ("紧邻", "旁边", "附近", "旁", "之间", "旁侧")
# 机动车通行路面/机动车道：人工也按「堵通道」标（b5-46「停在机动车通行路面上」）
PASS_ROAD = ("通行路面", "通行空间", "机动车通行", "行车道")
# 他牌车：本项目主体是理想；画面里顺带出现的他牌车即使描述里带违规动作，也不算违规事实。
# 卢章抽样反例：同一画面里理想跨位是真的，右侧捷途"跨位"其实停放规范 → 按他牌过滤掉，禁止误报。
OTHER_BRAND = ("理想", "捷途", "JETOUR", "问界", "小米", "蔚来", "特斯拉", "比亚迪", "宝马", "奔驰",
               "奥迪", "大众", "丰田", "本田", "吉利", "极氪", "小鹏", "领克", "哈弗", "长安",
               "奇瑞", "荣威", "名爵", "零跑", "岚图", "阿维塔", "智界", "五菱", "传祺", "埃安",
               "红旗", "别克", "福特", "日产", "沃尔沃", "凯迪拉克", "雷克萨斯", "保时捷")
# 变道语境：车轮压车道实线/车道线时，用来区分「变道压线」和「随便压线」
LANE_MOVE = ("相邻车道", "左侧车道", "右侧车道", "车道分隔线", "车道实线", "切入", "驶入",
             "变道", "并线", "加塞", "跨越车道")
LINE = ("实线", "导流线", "车道线", "标线", "停止线", "黄线", "白线", "边线", "车位线",
        "车位分隔线", "车位分界线", "车位边线")
PASS = ("通道", "出入口", "消防通道", "堵住", "堵死", "堵塞")
# “紧邻/贴近/靠近 通道”只是位置描述，不等于占用；必须出现真正的占用说法
NEAR = ("紧邻", "靠近", "贴近", "相邻", "旁边", "之间")
OCCUPY = ("占用", "占据", "堵住", "堵死", "堵塞", "挡住", "通道内", "通道区域",
           "通行通道内", "通道上")
# 堵通道要有“真的被阻断”的证据，不能只看“停在通道旁/通道内”（b5-22 误报）：
#   1) 强阻断词：横跨/横挡/堵住/堵死/堵塞/挡住/无法通行/通行受阻/占满/截断
#   2) 封闭或受限通道语境：地下车库/地库/停车楼/消防通道/单行道 —— 停在通道内即视为占用
#   3) 露天停车场/地面停车场的「通行通道」不算堵通道（通道宽，靠边停放不构成阻断）
BLOCK_STRONG = ("横跨", "横挡", "横向阻挡", "阻断", "堵住", "堵死", "堵塞", "挡住",
                "无法通行", "不能通行", "无法通过", "通行受阻", "过不去", "占满",
                "完全占满", "截断", "挡住去路", "阻碍通行")
GARAGE_CTX = ("地下车库", "地库", "地下停车", "停车楼", "车库通道", "行车通道",
              "单行道", "消防通道", "安全出口", "门洞", "道闸", "闸口")
OPEN_LOT = ("露天停车场", "露天停车", "地面停车场", "停车场内", "路边停车场",
            "露天车位", "室外停车场")
DRIVING_PASS = ("行驶在", "驶过", "经过", "穿过", "通过通道", "正在行驶", "行车中",
                "驶入通道", "沿通道行驶")
# 拍摄车 = 记录仪所在车，不是被分析的主体；它的描述不能当违规事实
EGO = ("拍摄车", "本车", "视频车", "行车记录仪所在车")
WALK = ("人行道", "盲道", "非机动车道", "黄线区", "黄色标线")


def _negative(q: str) -> bool:
    return any(n in q for n in NEG)


def _frames_ok(fr, strict: bool = False, need: int = 2) -> bool:
    """静态违规 1 帧即可证，动态违规要 2 帧；strict=True 时还要求帧号连续。"""
    if not isinstance(fr, list) or len(fr) < need:
        return False
    try:
        xs = sorted(int(x) for x in fr)
    except Exception:
        return False
    if not strict:
        return True
    return all(b - a <= 2 for a, b in zip(xs, xs[1:]))


def _from_wheel_line(geom: dict, strict: bool = False):
    """优先读 geometry.wheel_line：模型直接给车轮-标线关系，不再靠 quote 猜。

    同一 (wheel,line,side) 跨帧重复的条目会折叠成一条，frames 合并。
    """
    wl = geom.get("wheel_line")
    if not isinstance(wl, list) or not wl:
        return None
    groups, order = {}, []
    for w in wl:
        if not isinstance(w, dict):
            continue
        side = str(w.get("side") or "")
        line = str(w.get("line") or "")
        if side not in ("线内", "线上", "线外"):
            continue
        key = (str(w.get("wheel") or "?"), line, side)
        if key not in groups:
            groups[key] = []
            order.append(key)
        try:
            groups[key].append(int(w.get("frame")))
        except Exception:
            pass
    types, ev = [], []
    for key in order:
        wheel, line, side = key
        frames = groups[key]
        ev.append("%s %s %s%s" % (wheel, line or "?", side,
                                  ("×%d" % len(frames)) if len(frames) > 1 else ""))
        if "消防" in line:
            types.append("堵通道")
        elif "通道" in line:
            if side == "线外":
                types.append("堵通道")
        elif "禁停" in line or "网格" in line:
            types.append("停禁停区")
        elif "盲道" in line:
            types.append("停人行道或黄线区")
        elif "斑马" in line or "人行横道" in line:
            # 车轮压在斑马线上（线上）算压线；整轮在斑马线区域内（线内）交复核，避免等灯误判
            if side == "线上":
                types.append("压线")
        elif any(k in line for k in ("黄线", "黄色标线")):
            # 车轮压黄线 = 压线；整轮停在黄线区内才按占黄线区处理（all-112 实测）
            if side == "线上":
                types.append("压线")
            elif side == "线内":
                types.append("停人行道或黄线区")
        elif any(k in line for k in ("车位", "分隔", "边线")):
            if side == "线外":
                types.append("占两个车位")
            elif side == "线上":
                types.append("压线")
        elif any(k in line for k in ("实线", "导流线", "车道")):
            if side in ("线上", "线外"):
                types.append("压线")
    if not types:
        return None
    frames = sorted({f for fs in groups.values() for f in fs})
    if not frames:
        return None
    if strict and any(b - a > 2 for a, b in zip(frames, frames[1:])):
        return None
    typ = "占两个车位" if "占两个车位" in types else types[0]
    return {"type": typ, "frames": frames,
            "quote": ("wheel_line: " + "; ".join(ev))[:80], "rule": "wheel_line"}


# 两辆车各停在一个车位里 不是 一辆车占两个车位（b5-165 误判）
# 出现 两辆/两台 + 相邻/并排 + 车位 时，SLOT 关键词不算跨位
_TWO_CARS = ("两辆", "两台", "两车", "2辆", "2台")
_ADJACENT = ("相邻", "并排", "挨着", "旁边", "毗邻")


def _two_cars_two_spaces(q: str) -> bool:
    return (any(k in q for k in _TWO_CARS)
            and any(k in q for k in _ADJACENT)
            and "车位" in q)


def _block_evidence(q: str) -> bool:
    """堵通道必须能证明“通行被阻断”，而不是“车停在通道附近”。"""
    if any(k in q for k in DRIVING_PASS):
        return False          # 正在通道里行驶，不是占用
    if any(k in q for k in BLOCK_STRONG):
        return True
    if any(k in q for k in GARAGE_CTX):
        return True           # 地库/消防/单行等受限通道，停在通道内即占用
    if any(k in q for k in OPEN_LOT):
        return False          # 露天停车场通道宽，靠边停不构成阻断
    return False
def _type_of(fact: dict, geometry: dict) -> str:
    q = str(fact.get("quote") or "")
    t = str(fact.get("type") or "")
    if _negative(q):
        return ""
    if not _two_cars_two_spaces(q):
        if any(k in q for k in SLOT):
            return "占两个车位"
        if "车位" in q and any(k in q for k in SLOT_SPAN):
            return "占两个车位"
    if t == "reverse" or "逆行" in q or ("逆向" in q):
        return "逆行"
    if "对向" in q and ("本车道" in q or "同向" in q or "迎面" in q):
        return "逆行"
    if t == "red_light" and ("闯" in q or "越过停止线" in q or "通过路口" in q):
        return "闯红灯"
    # “紧邻/靠近 通道”不是占用通道（all-112 曾被这里误判成堵通道）
    _park = ("停在", "停放在", "占用", "占据", "堵住", "堵死", "堵塞", "堵了")
    if (any(k in q for k in PASS) or any(k in q for k in PASS_ROAD)) \
            and any(v in q for v in _park) \
            and not (any(k in q for k in NEAR) and not any(k in q for k in OCCUPY)) \
            and _block_evidence(q):
        return "堵通道"
    if any(v in q for v in ("斜向停放", "斜停", "横停")) and ("通行区域" in q or "通道" in q or "出入口" in q):
        if _block_evidence(q) or any(k in q for k in ("出入口", "消防", "安全出口")):
            return "堵通道"
    # 车身/车头“位于车库通道内”（不是开车通过）：地下车库行车通道被占（b5-218）
    # 只认车库/行车通道语境；铁路道口、站台等不算（all-186 曾在这里误报）
    if (any(k in q for k in ("车库通道", "行车通道", "通行通道", "通道内", "通道区域", "通道区域"))
            and any(k in q for k in ("车身", "车头", "车尾", "车轮", "轮"))
            and not any(k in q for k in ("通过", "行驶", "驶过", "经过", "穿过", "道口", "铁轨", "铁路", "站台"))
            and _block_evidence(q)):
        return "堵通道"
    # 车轮压在减速带/盲道，且车身紧邻通道口：按占用通道处理
    if ("减速带" in q or "盲道" in q) and ("通道" in q or "出入口" in q) and _block_evidence(q):
        return "堵通道"
    if any(k in q for k in WALK):
        return "停人行道或黄线区"
    if any(k in q for k in LINE) and any(v in q for v in ("压", "超出", "越过", "跨")):
        return "压线"
    # 车身位于导流线区域内也算压线/占道（b3-035：实线变道后停在导流线里）
    if "导流线" in q and any(v in q for v in ("位于", "进入", "占用", "停", "挤入")):
        return "压线"
    if "跨" in q and any(k in q for k in LINE):
        return "压线"
    # 加塞/别车/强行并线：落“变道加塞”，不要落到堵通道（枚举里有这条，之前没有规则）
    if t in ("加塞或别车", "变道加塞") or any(k in q for k in ("加塞", "别车", "强行并线", "强行并入", "强行挤入")):
        return "变道加塞"
    # 模型把事实类型写成“变道”，且描述车身/车轮在相邻车道的分隔线上 → 变道压线（b5-134）
    if ("变道" in str(t or "") or t == "变道") and any(
            k in q for k in ("车道分隔线", "相邻车道的车道", "跨越车道", "压在车道")):
        return "变道加塞"
    # lane_change 事实本身只是“在变道”，能判的只有压线；原来的“变道压线”不在枚举里，已废弃
    if t == "lane_change" and ("跨" in q or "压" in q or "并线" in q):
        return "压线"
    # 几何给了 crossing 且能看到车位线，但描述没写“跨”：按占位处理（弱证据不升级）
    if geometry.get("boundary_relation") == "crossing" and geometry.get("slot_lines_visible"):
        if "车位" in q and ("停" in q or "斜" in q):
            return "占两个车位"
    return ""


def _other_brand_only(q: str, brand: str = "", target_brand: str | None = None) -> bool:
    """主体是目标品牌、但事实描述的是画面里另一辆他牌车 → 不算违规（禁止误报）。

    注意：如果主体本身就被认成他牌（主体识别错），保留事实——那是识别问题，不是误报。
    卢章抽样反例（地库 13 号区）：目标车跨位是真的，右侧捷途“跨位”是假的。
    """
    _target = str(target_brand or TARGET_BRAND).strip()
    if _target and _target in q:
        return False
    if not any(b in q for b in OTHER_BRAND):
        return False
    return str(brand or "").strip() in ("", _target, "unknown")


def _is_crosswalk(v: dict) -> bool:
    q = str(v.get("quote") or "")
    return ("斑马" in q) or ("人行横道" in q)


def _shoulder_violation(answer: dict):
    """轮/车身压在路肩、路缘、绿化带、花坛上 → 停人行道或黄线区。"""
    if not isinstance(answer, dict):
        return None
    for f in (answer.get("facts") or []):
        if not isinstance(f, dict):
            continue
        q = str(f.get("quote") or "")
        if not any(k in q for k in SHOULDER):
            continue
        if not any(k in q for k in SHOULDER_ON):
            continue
        if any(k in q for k in SHOULDER_NEAR):
            continue
        if not any(k in q for k in ("车轮", "轮", "车身", "车头", "车尾")):
            continue
        fr = f.get("frames")
        if not isinstance(fr, list) or not fr:
            continue
        try:
            frames = [int(x) for x in fr]
        except Exception:
            continue
        return {"type": "停人行道或黄线区", "frames": frames,
                "quote": q[:60], "rule": "shoulder"}
    return None


def extract(answer: dict, strict_segments: bool = False, target_brand: str | None = None) -> list:
    """返回 [{type, frames, quote, rule}]，按类型去重，保留证据帧最多的一条。

    在原始抽取外面套一层「事实→类型」对齐闸门（20261221 实测后加的）：
      1. 堵通道：没有落点证据（出入口/消防/斜横停/占用）且只有 1 帧 → 不判；
      2. 斑马线线上：有变道/行驶描述时是在正常通过，不判压线；
      3. 路肩/路缘/绿化带：轮/车身真的压上/进入 → 记“停人行道或黄线区”。
    这三条在 34 条真实内容上把 FP 从 2 压到 0、TP 从 2 提到 3；170 条金标重放零回归。
    """
    # 品牌门（2026-12-22 口径）：主体必须等于当前 target_brand；
    # 分析层全品牌通用，只有“下违规结论”按客户配置。
    _subject = answer.get("subject") or {}
    _target = str(target_brand or TARGET_BRAND).strip()
    _brand = str(_subject.get("brand") or "").strip()
    _brand_evidence = str(_subject.get("brand_evidence") or "").strip().lower()
    # 判定侧还必须同跑给出非 unknown 的可视品牌证据。
    if _brand != _target or not _brand_evidence or _brand_evidence in ("unknown", "none", "n/a", "null", "无"):
        return []

    base = _extract_raw(answer, strict_segments, _target)
    if not base:
        extra = _shoulder_violation(answer)
        return [extra] if extra else []
    out = []
    quotes = " ".join(str(f.get("quote") or "") for f in (answer.get("facts") or [])
                      if isinstance(f, dict))
    driving = any(k in quotes for k in DRIVING_TEXT)
    for v in base:
        t = v["type"]
        if t == "堵通道" and not any(k in str(v.get("quote") or "") for k in PASS_ANCHOR) \
                and len(v.get("frames") or []) < 2:
            continue
        if t == "压线" and _is_crosswalk(v) and driving:
            continue
        out.append(v)
    if not any(v["type"] == "停人行道或黄线区" for v in out):
        extra = _shoulder_violation(answer)
        if extra:
            out.append(extra)
    return out


def _extract_raw(answer: dict, strict_segments: bool = False, target_brand: str | None = None) -> list:
    """原始抽取（未过闸门）。"""
    if not isinstance(answer, dict):
        return []
    geometry = answer.get("geometry") or {}
    best = {}
    wl = _from_wheel_line(geometry, strict_segments)
    if wl:
        quotes = " ".join(str(x.get("quote") or "") for x in (answer.get("facts") or [])
                          if isinstance(x, dict))
        # 等红灯/停止线前静止，不算违停
        if wl["type"] in ("停人行道或黄线区", "占两个车位") and any(
                k in quotes for k in ("等红灯", "等待红灯", "停止线前", "等灯")):
            return []
        # 车轮压在车位分隔线上，若事实明确说占用两个车位，按“占两个车位”记
        if wl["type"] == "压线" and any(k in quotes for k in
                tuple(SLOT) + SLOT_SPAN):
            wl["type"] = "占两个车位"
        # 占两个车位必须有 >=2 个车轮压线，或 >=2 帧证据；只有一轮一帧时降级复核
        if wl["type"] == "占两个车位":
            wheels = {str(w.get("wheel")) for w in (geometry.get("wheel_line") or [])
                      if isinstance(w, dict) and w.get("side") in ("线上", "线外")}
            if len(wheels) < 2 and len(wl.get("frames") or []) < 2:
                return []
        # 压线收紧：车道实线必须有“变道/并线/越线”描述才能判压线；
        # 但如果事实里有车道切换语境（左侧/相邻车道、切入、驶入…），说明是变道压线（b5-19），
        # 记「变道加塞」而不是直接丢掉——丢掉等于漏判。
        if wl["type"] == "压线":
            lines = [str(w.get("line") or "") for w in (geometry.get("wheel_line") or []) if isinstance(w, dict)]
            if lines and all(any(k in l for k in ("实线", "车道线")) for l in lines):
                if any(k in quotes for k in ("变道", "并线", "越线", "跨越", "加塞")):
                    pass
                elif any(k in quotes for k in LANE_MOVE):
                    wl["type"] = "变道加塞"
                    wl["rule"] = "wheel_line+lane_change"
                    return [wl]
                else:
                    return []
        # wheel_line 是直接证据：有它就只认它，不再用 quote 关键词补
        return [wl]
    _brand = str((answer.get("subject") or {}).get("brand") or "").strip()
    for f in (answer.get("facts") or []):
        if not isinstance(f, dict):
            continue
        if f.get("subject") not in (None, "target"):
            continue
        _q = str(f.get("quote") or "")
        if _ego_actor(_q):
            continue
        if _other_brand_only(_q, _brand, target_brand):
            continue
        fr = f.get("frames")
        typ = _type_of(f, geometry)
        if not typ:
            continue
        # 占用类必须出现“停/停放/静止”，否则视为行车描述，不判
        _q = str(f.get("quote") or "")
        if typ in ("堵通道", "停人行道或黄线区") and not any(
                k in _q for k in ("停在", "停放在", "停放", "静止", "斜停", "横停", "停着", "停车", "充电")):
            # 例外：车库/行车通道里“车身位于通道内”同样算占道（b5-218），但不是行车通过
            if not (typ == "堵通道"
                    and any(k in _q for k in ("车库通道", "行车通道", "通行通道", "通道内", "通道区域"))
                    and any(k in _q for k in ("车身", "车头", "车尾"))
                    and not any(k in _q for k in ("通过", "行驶", "驶过", "经过", "穿过"))):
                continue
        static = typ in ("堵通道", "停人行道或黄线区", "占两个车位", "停禁停区")
        if not _frames_ok(fr, strict_segments, 1 if static else 2):
            continue
        cand = {"type": typ, "frames": [int(x) for x in fr],
                "quote": str(f.get("quote") or "")[:60], "rule": "keyword"}
        old = best.get(typ)
        if old is None or len(cand["frames"]) > len(old["frames"]):
            best[typ] = cand
    # 组合规则：一条事实说车轮压减速带/盲道、另一条说紧邻通道口 → 占用通道
    if not best:
        has_bump = any(("减速带" in str(f.get("quote") or "") or "盲道" in str(f.get("quote") or ""))
                       for f in (answer.get("facts") or []) if isinstance(f, dict))
        has_pass = any(("通道" in str(f.get("quote") or "") or "出入口" in str(f.get("quote") or ""))
                       for f in (answer.get("facts") or []) if isinstance(f, dict))
        if has_bump and has_pass:
            fr = []
            for f in (answer.get("facts") or []):
                if isinstance(f, dict) and isinstance(f.get("frames"), list):
                    fr += [int(x) for x in f["frames"] if str(x).isdigit()]
            fr = sorted(set(fr))
            if len(fr) >= 2:
                best["堵通道"] = {"type": "堵通道", "frames": fr,
                                  "quote": "车轮压减速带/盲道 + 紧邻通道口", "rule": "combined"}
    return list(best.values())


def types(answer: dict, strict_segments: bool = False, target_brand: str | None = None) -> list:
    return [v["type"] for v in extract(answer, strict_segments, target_brand)]
def _ego_actor(q: str) -> bool:
    """这句事实是不是在说“拍摄车自己”（主体错位，不能判）。"""
    for k in EGO:
        i = q.find(k)
        if i < 0:
            continue
        tail = q[i + len(k):i + len(k) + 4]
        if tail.startswith(("停在", "停放", "行驶", "位于", "在", "占", "开")):
            return True
    return False
