# -*- coding: utf-8 -*-
"""规则层与品牌映射的回归测试（不联网、不调模型）。

跑法：python eval/test_rules_regression.py
覆盖：
  1) 堵通道必须证明“通行被阻断”——露天停车场/行驶中不算，地库/消防/横跨算；
  2) 型号字→品牌映射：长词优先、泛称过滤、多品牌识别；
"""
from __future__ import annotations

import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import violations as VIO  # noqa: E402
from modelname_map import brands_of, match_all, match_brand  # noqa: E402
import platform_evidence as PE  # noqa: E402

FAILED = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + name + "  got=%r want=%r" % (got, want))
    if not ok:
        FAILED.append(name)


def one(quote, ftype="other", brand="理想"):
    fact = {"type": ftype, "subject": "target", "frames": [1, 2], "quote": quote}
    return VIO.extract({"subject": {"present": True, "brand": brand, "brand_evidence": "1", "subject_from": "salient"},
                        "facts": [fact]}, strict_segments=False)


def types_of(quote, ftype="other"):
    return [x["type"] for x in one(quote, ftype)]


def test_block_channel():
    print("[堵通道门]")
    # 露天停车场通道 + 靠边停 → 不是堵通道（b5-22 误报）
    check("b5-22 露天停车场通道内停放", types_of("白色理想SUV停在露天停车场的通行通道内"), [])
    check("b5-22 车尾紧贴警示柱占据通道空间",
          types_of("白色理想SUV车尾紧贴红白条纹警示柱，车身占据通行通道空间"), [])
    check("b5-22 行驶在通道内", types_of("白色理想SUV行驶在露天停车场的通行通道内"), [])
    # 地库/受限通道内停放 → 是堵通道（b5-218）
    check("b5-218 地库通行通道内", types_of("银色理想SUV车头朝向通道，停在地下车库通行通道内", "单行道或地库违停"), ["堵通道"])
    check("b5-218 地库行车通道",
          types_of("银色理想SUV车头朝向通道，车身前部位于地下车库行车通道内", "单行道或地库违停"), ["堵通道"])
    # 明确阻断 → 是堵通道
    check("横停堵住出入口", types_of("理想SUV横停在通道上，堵住出入口"), ["堵通道"])
    # 只是“横跨/通过”、没有停车描述 → 视为行车，不判（防止把正常通过当占道）
    check("横跨通道但未停（行车）", types_of("理想SUV横跨在通道上，堵住出入口"), [])
    check("消防通道", types_of("理想SUV停在消防通道上"), ["堵通道"])


def test_two_cars():
    print("[两车两车位]")
    # 两辆车各停一个车位，不是一辆车占两个车位（b5-165 误判）
    check("两辆理想停在相邻两个车位", types_of("两辆白色理想汽车停在相邻的两个车位内，两车之间的通道区域立有充电桩"), [])
    check("一台车跨占两个车位", types_of("白色理想SUV跨压相邻两个车位的分隔线停放"), ["占两个车位"])
    check("单车轮压车位分隔线", types_of("理想SUV右侧车轮压在车位分隔线上"), ["压线"])


def test_garage_channel_variants():
    print('[车库通道写法]')
    check('地下车库通行通道区域内',
          types_of('银色理想SUV车头朝向通道，车身位于地下车库通行通道区域内。', '单行道或地库违停'),
          ['堵通道'])
    check('地库行车通道内',
          types_of('银色理想SUV车头朝向通道，车身前部位于地下车库行车通道内。', '单行道或地库违停'),
          ['堵通道'])
    check('露天停车场通行通道仍不算',
          types_of('白色理想SUV停在露天停车场的通行通道内'),
          [])

def test_model_map():
    print("[型号字映射]")
    check("理想L系列", brands_of("黑色理想L系列SUV斜向停放"), ["理想"])
    check("五菱宏光MINI EV", brands_of("白色五菱宏光MINI EV车身骑跨车位线"), ["五菱"])
    check("多品牌", brands_of("小米SU7与问界M9并排停放"), ["小米", "问界"])
    check("泛称不判品牌", brands_of("理想车主将车停在充电位"), [])
    check("长词优先 L7 不拆成 L 系列", match_brand("理想L7停在门口")[0], "理想")
    check("长词优先：series", match_brand("理想L7停在门口")[1], "L7")
    check("无命中返回 None", match_brand("一辆白色轿车停在路边")[0], None)
    check("Tesla 双型号同品牌", brands_of("Model Y 与 Model 3 同框"), ["特斯拉"])
    check("智界前缀归一", PE._brand_mention("疑似华为智界")["brands"], ["华为"])
    check("小鹏型号归一", PE._brand_mention("疑似小鹏X9")["brands"], ["小鹏"])
    check("平台内部标记剥离", PE.clean_fact_text("可见车身压线\n【细判 L1 候选：内部话术】\n后续"), "可见车身压线")


def main():
    test_block_channel()
    test_two_cars()
    test_garage_channel_variants()
    test_model_map()
    print()
    if FAILED:
        print("失败 %d 项：%s" % (len(FAILED), ", ".join(FAILED)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
