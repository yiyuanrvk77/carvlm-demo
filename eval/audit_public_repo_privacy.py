# -*- coding: utf-8 -*-
"""公开仓库隐私/密钥审计：扫 tracked 文本文件，命中只打印脱敏样例。

用法：
  python eval/audit_public_repo_privacy.py              # secret 命中则退出 1；plate/phone/path 只告警
  python eval/audit_public_repo_privacy.py --json       # 机器可读汇总

默认只扫 git ls-files 里的文本扩展名与 <= 20MB 文件；不读未跟踪的本地快照/媒体。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROVINCES = "京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼"
PLATE_RE = re.compile(r"[" + PROVINCES + r"][A-Z][·•.\-\s]?[A-Z0-9]{4,6}")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
PATH_RE = re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+")
SECRET_RES = [
    re.compile(r"ak_[0-9a-f]{8}-[0-9a-f-]{20,}", re.I),
    re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9._-]{20,}(?![A-Za-z0-9_-])"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
]
TEXT_EXT = ("py", "js", "mjs", "json", "jsonl", "md", "txt", "csv", "html", "css", "yml", "yaml", "ts", "tsx")


def mask(s):
    s = str(s or "")
    if len(s) <= 4:
        return "****"
    return s[:2] + "*" * (len(s) - 3) + s[-1]


def tracked_files():
    out = subprocess.check_output(["git", "-C", ROOT, "ls-files", "-z"])
    return [x for x in out.decode("utf-8", "replace").split("\0") if x]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-size-mb", type=float, default=20.0)
    args = ap.parse_args(argv)
    limit = int(args.max_size_mb * 1024 * 1024)
    rows = []
    totals = {"secret": 0, "plate": 0, "phone": 0, "path": 0}
    files_flagged = set()
    all_files = tracked_files()
    for rel in all_files:
        if not rel.lower().endswith(TEXT_EXT):
            continue
        p = os.path.join(ROOT, rel)
        try:
            if os.path.getsize(p) > limit:
                continue
            text = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        hits = {}
        secrets = []
        for rx in SECRET_RES:
            secrets.extend(rx.findall(text))
        secrets = sorted(set(secrets))
        if secrets:
            hits["secret"] = [mask(x) for x in secrets[:5]]
            totals["secret"] += len(secrets)
        plates = sorted(set(PLATE_RE.findall(text)))
        if plates:
            hits["plate"] = [mask(x) for x in plates[:5]]
            totals["plate"] += len(plates)
        phones = sorted(set(PHONE_RE.findall(text)))
        if phones:
            hits["phone"] = [mask(x) for x in phones[:5]]
            totals["phone"] += len(phones)
        paths = sorted(set(PATH_RE.findall(text)))
        if paths:
            hits["path"] = [mask(x) for x in paths[:5]]
            totals["path"] += len(paths)
        if hits:
            rows.append({"file": rel, **hits})
            files_flagged.add(rel)
    out = {"tracked_files": len(all_files), "flagged_files": len(files_flagged), "totals": totals, "rows": rows}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print("tracked=%d flagged=%d secret=%d plate=%d phone=%d local_path=%d" % (
            out["tracked_files"], out["flagged_files"], totals["secret"], totals["plate"], totals["phone"], totals["path"]))
        for row in rows:
            print("-", row["file"], {k: v for k, v in row.items() if k != "file"})
    return 1 if totals["secret"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
