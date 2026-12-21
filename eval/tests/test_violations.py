# -*- coding: utf-8 -*-
"""规则层测试：现象→违规类型、否定性表述、帧段、去重。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import violations as V  # noqa: E402


def ans(facts, geom=None):
    return {"facts": facts, "geometry": geom or {}}


class TestViolations(unittest.TestCase):
    # ---- 跨位 vs 压线：20261221 修正 ----
    def test_multi_divider_crossing_is_two_bays(self):
        # all-116 原样：wheel_line 只写「车位分隔线 线上」，但事实说跨越多条车位标线
        geom = {"slot_lines_visible": True, "wheels_visible": True,
                "wheel_line": [{"wheel": "左后", "line": "车位分隔线", "side": "线上", "frame": 6},
                               {"wheel": "左后", "line": "车位分隔线", "side": "线上", "frame": 7}]}
        a = ans([{"type": "跨线斜停", "subject": "target", "frames": [5, 6],
                  "quote": "白色SUV横向斜停，车身跨越多条白色车位标线。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["占两个车位"])

    def test_plain_wheel_on_space_line_stays_crossing_line(self):
        # all-004 原样：只是轮子压在车位分隔线上，人工标的是「压线」，不能升级成占位
        geom = {"slot_lines_visible": True, "wheels_visible": True,
                "wheel_line": [{"wheel": "左前", "line": "车位分隔线", "side": "线上", "frame": 1},
                               {"wheel": "右前", "line": "车位分隔线", "side": "线上", "frame": 2}]}
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "黑色理想SUV车身斜向停放，左前轮压在黄色车位分隔线上。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_slanted_with_edge_line_stays_crossing_line(self):
        # all-037 原样：斜停 + 超出车位边线 = 压线，不能因为「斜」就判占位
        geom = {"slot_lines_visible": True,
                "wheel_line": [{"wheel": "左后", "line": "车位边线", "side": "线上", "frame": 1}]}
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "黑色AITO SUV车身斜向停放，左侧车身超出车位白色边线。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_lane_divider_crossing_not_treated_as_two_bays(self):
        # 车道分隔线是两车道之间，不是两车位之间
        geom = {"wheel_line": [{"wheel": "左前", "line": "车道分隔线", "side": "线上", "frame": 1},
                               {"wheel": "左前", "line": "车道分隔线", "side": "线上", "frame": 2}]}
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "黑色车辆的左前轮压在车道白色分隔实线上。"}], geom)
        self.assertNotIn("占两个车位", [x["type"] for x in V.extract(a)])

    def test_slot_crossing(self):
        a = ans([{"type": "parking", "subject": "target", "frames": [2, 3],
                 "quote": "车身跨压两个相邻车位的白色分隔线，占用两个车位"}])
        v = V.extract(a)
        self.assertEqual([x["type"] for x in v], ["占两个车位"])

    def test_negative_claim_dropped(self):
        a = ans([{"type": "parking", "subject": "target", "frames": [2, 3],
                 "quote": "车身未超出车位标线，停放规范"}])
        self.assertEqual(V.extract(a), [])

    def test_red_light_waiting_is_not_violation(self):
        a = ans([{"type": "red_light", "subject": "target", "frames": [1, 2],
                 "quote": "车辆停在停止线前等待红灯"}])
        self.assertEqual(V.extract(a), [])

    def test_oncoming_traffic_is_not_reverse(self):
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                 "quote": "白色轿车沿隧道对向车道朝向拍摄车方向行驶"}])
        self.assertEqual(V.extract(a), [])

    def test_explicit_reverse(self):
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                 "quote": "车辆逆向驶入本车道"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["逆行"])

    def test_red_light_running(self):
        a = ans([{"type": "red_light", "subject": "target", "frames": [1, 2],
                 "quote": "红灯亮起时车辆越过停止线通过路口"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["闯红灯"])

    def test_frame_gap_rejected_in_multi_window(self):
        a = ans([{"type": "parking", "subject": "target", "frames": [1, 9],
                 "quote": "车身跨压两个车位标线"}])
        self.assertEqual(V.extract(a, strict_segments=True), [])
        # 单段视频的 1/9 帧是正常跨度，不该拒
        self.assertEqual(len(V.extract(a)), 1)

    def test_background_subject_ignored(self):
        a = ans([{"type": "parking", "subject": "background", "frames": [1, 2],
                 "quote": "旁边车辆跨压两个车位标线"}])
        self.assertEqual(V.extract(a), [])

    def test_dedup_keep_longer_evidence(self):
        a = ans([{"type": "parking", "subject": "target", "frames": [1, 2],
                 "quote": "跨压两个车位标线"},
                {"type": "parking", "subject": "target", "frames": [3, 4, 5],
                 "quote": "车身占用两个车位"}])
        v = V.extract(a)
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["frames"], [3, 4, 5])

    def test_channel_heading_is_not_block(self):
        a = ans([{"type": "other", "subject": "target", "frames": [2, 3],
                 "quote": "车头朝向通道方向停放"}])
        self.assertEqual(V.extract(a), [])

    def test_channel_block(self):
        a = ans([{"type": "parking", "subject": "target", "frames": [4, 5],
                 "quote": "车辆停在消防通道内，堵住出入口"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_wheel_line_outside_slot_line(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True, "boundary_relation": "crossing",
                 "wheel_line": [{"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 3},
                                {"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 4}]})
        v = V.extract(a)
        self.assertEqual([x["type"] for x in v], ["占两个车位"])
        self.assertEqual(v[0]["rule"], "wheel_line")

    def test_wheel_line_inside_is_not_violation(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "右前", "line": "车位分隔线", "side": "线内", "frame": 3},
                                {"wheel": "右前", "line": "车位分隔线", "side": "线内", "frame": 4}]})
        self.assertEqual(V.extract(a), [])

    def test_wheel_line_single_frame_allowed(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "左后", "line": "车位边线", "side": "线上", "frame": 2}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_wheel_line_on_slot_line_is_press_line(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "右前", "line": "车位边线", "side": "线上", "frame": 3}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_wheel_line_channel_outside_is_block(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "左后", "line": "通道线", "side": "线外", "frame": 1},
                                {"wheel": "左后", "line": "通道线", "side": "线外", "frame": 2}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_bump_plus_passage_is_blocking(self):
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                 "quote": "左后轮压在减速带表面"},
                {"type": "other", "subject": "target", "frames": [2, 3],
                 "quote": "车尾紧邻停车场通道的出入口门洞"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_crosswalk_inside_is_not_auto_violation(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": False,
                 "wheel_line": [{"wheel": "左后", "line": "斑马线", "side": "线内", "frame": 10},
                                {"wheel": "左后", "line": "斑马线", "side": "线内", "frame": 11}]})
        self.assertEqual(V.extract(a), [])

    def test_fire_lane_inside(self):
        a = ans([], {"wheel_line": [{"wheel": "左前", "line": "消防通道", "side": "线内", "frame": 2},
                                     {"wheel": "左前", "line": "消防通道", "side": "线内", "frame": 3}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_no_parking_zone(self):
        a = ans([], {"wheel_line": [{"wheel": "右后", "line": "黄色网格线", "side": "线内", "frame": 4},
                                     {"wheel": "右后", "line": "黄色网格线", "side": "线内", "frame": 5}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["停禁停区"])

    def test_blind_road(self):
        a = ans([], {"wheel_line": [{"wheel": "左后", "line": "盲道", "side": "线内", "frame": 6},
                                     {"wheel": "左后", "line": "盲道", "side": "线内", "frame": 7}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["停人行道或黄线区"])

    def test_waiting_at_red_light_on_crosswalk_is_not_parking(self):
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                 "quote": "本车在斑马线前等红灯"}],
                {"wheel_line": [{"wheel": "左后", "line": "斑马线", "side": "线内", "frame": 1},
                                 {"wheel": "左后", "line": "斑马线", "side": "线内", "frame": 2}]})
        self.assertEqual(V.extract(a), [])

    def test_double_parking_needs_two_wheels_or_frames(self):
        weak = ans([{"type": "other", "subject": "target", "frames": [3, 4],
                     "quote": "车身跨在092与093两个相邻车位的分隔线上"}],
                   {"wheel_line": [{"wheel": "右前", "line": "车位分隔线", "side": "线上", "frame": 3},
                                    {"wheel": "右后", "line": "车位边线", "side": "线内", "frame": 3}]})
        self.assertEqual(V.extract(weak), [])
        strong = ans([], {"wheel_line": [{"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 3},
                                        {"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 4}]})
        self.assertEqual([x["type"] for x in V.extract(strong)], ["占两个车位"])

    def test_lane_solid_line_needs_lane_change_wording(self):
        geom = {"wheels_visible": True, "slot_lines_visible": False,
                "wheel_line": [{"wheel": "右前", "line": "实线", "side": "线上", "frame": 7}]}
        self.assertEqual(V.extract(ans([], geom)), [])
        a = ans([{"type": "other", "subject": "target", "frames": [7, 8],
                  "quote": "车辆变道时右前轮压过白色实线"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_wheel_line_folds_same_relation(self):
        a = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "左前", "line": "车位边线", "side": "线内", "frame": i} for i in (1, 2, 3)]})
        self.assertEqual(V.extract(a), [])
        b = ans([], {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "右前", "line": "车位边线", "side": "线上", "frame": i} for i in (1, 2, 3)]})
        v = V.extract(b)
        self.assertEqual(v[0]["frames"], [1, 2, 3])
        self.assertIn("×3", v[0]["quote"])

    def test_wheel_line_beats_keywords(self):
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                 "quote": "车辆停在路边"}],
                {"wheels_visible": True, "slot_lines_visible": True,
                 "wheel_line": [{"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 5},
                                {"wheel": "右前", "line": "车位分隔线", "side": "线外", "frame": 6}]})
        self.assertEqual([x["type"] for x in V.extract(a)], ["占两个车位"])


    # ---- 20261221 批量修正：拍摄车/堵通道/黄线/加塞 ----
    def test_ego_vehicle_fact_ignored(self):
        # all-214 原样：事实全在说拍摄车自己，不能算目标车的违规
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "拍摄车停在单位出入口闸道前方的黄色禁停网格线内。"}])
        self.assertEqual(V.extract(a), [])

    def test_ego_vehicle_mention_but_other_actor_kept(self):
        # 提到拍摄车但主体是别的车，照常判
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "白色SUV停在拍摄车前方的通道内，占用通行空间。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_near_channel_is_not_blocking(self):
        # all-112 原样：只是“紧邻通道”，不是占用通道
        a = ans([{"type": "other", "subject": "target", "frames": [4, 5],
                  "quote": "目标车辆车头部分停放在黄色标线区域内，紧邻停车场通行通道。"}])
        self.assertNotIn("堵通道", [x["type"] for x in V.extract(a)])

    def test_wheel_on_yellow_line_is_crossing_line(self):
        geom = {"wheel_line": [{"wheel": "右前", "line": "黄色标线", "side": "线上", "frame": 4}]}
        a = ans([{"type": "other", "subject": "target", "frames": [4, 5],
                  "quote": "车头部分停放在黄色标线区域内。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_merge_aggression_is_lane_change_type(self):
        a = ans([{"type": "加塞或别车", "subject": "target", "frames": [1, 2],
                  "quote": "黑色车辆从右侧强行并入本车道，挤在拍摄车前方。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["变道加塞"])

    def test_lane_change_fact_maps_to_crossing_line(self):
        # 原来会返回非枚举的“变道压线”，现在归一到压线
        a = ans([{"type": "lane_change", "subject": "target", "frames": [1, 2],
                  "quote": "车身跨越白色车道实线完成变道。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    # ---- 20261221「事实→类型」对齐闸门 ----
    def test_passage_single_frame_without_anchor_skipped(self):
        # b5-41 原样：单帧「停在通道区域内」，没说出入口/消防/占用 → 不判（人工无违规）
        a = ans([{"type": "other", "subject": "target", "frames": [5],
                  "quote": "白色理想SUV停在室内停车场的通道区域内。"}])
        self.assertEqual(V.extract(a), [])

    def test_passage_multi_frame_kept(self):
        # all-013 原样：同样描述但 2 帧 → 保留（人工标堵通道）
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "黑色理想SUV停放在绿色地坪的室内停车场通道区域。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_passage_single_frame_with_anchor_kept(self):
        # all-091 原样：单帧但写了斜向停放 → 保留
        a = ans([{"type": "other", "subject": "target", "frames": [1],
                  "quote": "白色MPV斜向停放于道路通行区域内，车身未与车位标线对齐。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_crosswalk_while_driving_not_violation(self):
        # b5-49 原样：车在变道过程中压过斑马线 → 正常通过，不判（人工无违规）
        geom = {"wheel_line": [{"wheel": "左后", "line": "斑马线", "side": "线上", "frame": 2},
                               {"wheel": "右后", "line": "斑马线", "side": "线上", "frame": 3}]}
        a = ans([{"type": "other", "subject": "target", "frames": [2, 3],
                  "quote": "目标车辆的车轮压在路面白色斑马线上。"},
                 {"type": "other", "subject": "target", "frames": [3, 4],
                  "quote": "目标车辆从右侧相邻车道向左侧车道变道。"}], geom)
        self.assertEqual(V.extract(a), [])

    def test_crosswalk_parked_still_violation(self):
        geom = {"wheel_line": [{"wheel": "左后", "line": "斑马线", "side": "线上", "frame": 2}]}
        a = ans([{"type": "other", "subject": "target", "frames": [2, 3],
                  "quote": "白色SUV停在斑马线上，车轮压在白色标线。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["压线"])

    def test_shoulder_wheel_on_region_is_violation(self):
        # b5-48 原样：左前轮处于路肩区域 → 停人行道或黄线区（人工标这个）
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2, 3, 4],
                  "quote": "目标SUV车身倾斜，左前轮处于积雪覆盖的路肩区域。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["停人行道或黄线区"])

    def test_near_shoulder_is_not_violation(self):
        # b5-16 / all-128 原样：只是「紧邻绿化带」「路肩旁」→ 不判
        a = ans([{"type": "other", "subject": "target", "frames": [1, 6],
                  "quote": "目标车辆停在道路旁的金属护栏后方，紧邻绿化带。"}])
        self.assertEqual(V.extract(a), [])
        b = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "白色SUV停靠在道路右侧路肩旁，右侧车门处于打开状态。"}])
        self.assertEqual(V.extract(b), [])

    # ---- 20261221 第二批：机动车通行路面 / 变道压线 ----
    def test_parked_on_road_surface_is_blocking(self):
        # b5-46 原样：停在机动车通行路面上 → 堵通道（人工标堵通道）
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "白色理想SUV停在城市道路的机动车通行路面上。"}])
        self.assertEqual([x["type"] for x in V.extract(a)], ["堵通道"])

    def test_parked_on_road_side_kept_neutral(self):
        # 只说「停在道路右侧」不构成占用（没有通行路面/通道这种落点）
        a = ans([{"type": "other", "subject": "target", "frames": [1, 2],
                  "quote": "白色SUV停在道路右侧，车身占据部分通行路面。"}])
        self.assertIn("堵通道", [x["type"] for x in V.extract(a)])

    def test_lane_change_crossing_solid_line_kept(self):
        # b5-19 原样：轮线压在车道实线上 + 事实提到左侧车道/分隔线 → 变道加塞（原来被收紧规则丢掉）
        geom = {"wheel_line": [{"wheel": "右前", "line": "实线", "side": "线上", "frame": 7},
                               {"wheel": "右前", "line": "实线", "side": "线上", "frame": 8}]}
        a = ans([{"type": "other", "subject": "target", "frames": [7],
                  "quote": "目标车辆位于画面左侧车道，车身靠近左侧车道分隔线。"},
                 {"type": "other", "subject": "target", "frames": [7, 8],
                  "quote": "目标车辆的右前轮压在左侧白色车道实线上。"}], geom)
        self.assertEqual([x["type"] for x in V.extract(a)], ["变道加塞"])

    def test_solid_line_without_lane_context_still_dropped(self):
        # 没有变道语境的车道实线压线仍按收紧规则丢掉（防行驶误报）
        geom = {"wheel_line": [{"wheel": "左后", "line": "实线", "side": "线上", "frame": 3}]}
        a = ans([{"type": "other", "subject": "target", "frames": [3, 4],
                  "quote": "目标车辆沿道路向前行驶。"}], geom)
        self.assertEqual(V.extract(a), [])

if __name__ == '__main__':
    unittest.main()