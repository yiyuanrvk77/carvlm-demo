# -*- coding: utf-8 -*-
import io
p = "eval/run.py"
s = io.open(p, encoding="utf-8").read()
old = """    if not got:
        rec["status"] = "no_frames"
        rec["frames"] = 0
        return None"""
new = """    if not got:
        # 区分「平台没抽到帧」和「这条内容本来就没有可用画面」：
        # 后者是 text_only（纯文字帖 / 只有 42x42 占位封面），不是流水线故障。
        info = {}
        if args.maas_ak and task:
            try:
                info = FETCH.maas_media_info(task, args.maas_ak)
            except Exception:
                info = {}
        rec["maas_media"] = info
        has_visual = (info.get("n_frames") or 0) > 0 or any(
            k in ("image", "video") for k in (info.get("kinds") or []))
        if info and not has_visual:
            rec["status"] = "text_only"
            rec["reason"] = "unit_type:%s,no_usable_media" % (info.get("unit_type") or "?")
        else:
            rec["status"] = "no_frames"
        rec["frames"] = 0
        return None"""
if "text_only" not in s:
    assert old in s, "anchor not found"
    s = s.replace(old, new, 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched run.py")
else:
    print("already")