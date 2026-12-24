# -*- coding: utf-8 -*-
import io
p = "eval/test_rules_regression.py"
s = io.open(p, encoding="utf-8").read()
if "test_two_cars" not in s:
    block = (
        "def test_two_cars():\n"
        "    print(\"[两车两车位]\")\n"
        "    # 两辆车各停一个车位，不是一辆车占两个车位（b5-165 误判）\n"
        "    check(\"两辆理想停在相邻两个车位\", types_of(\"两辆白色理想汽车停在相邻的两个车位内，两车之间的通道区域立有充电桩\"), [])\n"
        "    check(\"一台车跨占两个车位\", types_of(\"白色理想SUV跨压相邻两个车位的分隔线停放\"), [\"占两个车位\"])\n"
        "    check(\"单车轮压车位线\", types_of(\"理想SUV右侧车轮压在车位分隔线上\"), [\"压线\"])\n"
        "\n\n"
    )
    s = s.replace("def test_model_map():", block + "def test_model_map():", 1)
    s = s.replace("    test_block_channel()\n    test_model_map()",
                  "    test_block_channel()\n    test_two_cars()\n    test_model_map()", 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched")
else:
    print("already")