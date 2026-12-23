# -*- coding: utf-8 -*-
import json, sys
sys.stdout.reconfigure(encoding="utf-8")
data = json.load(open("_info_elements_data_v2.json", encoding="utf-8"))
tpl = open("eval/_info_element_template_v2.html", encoding="utf-8").read()
html = tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False))
open("信息要素标注-第1批-26条-20261222.html", "w", encoding="utf-8").write(html)
open("信息要素标注-第1批-26条-20261222-v2.html", "w", encoding="utf-8").write(html)
print("written", len(html))