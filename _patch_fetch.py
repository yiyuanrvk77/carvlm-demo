# -*- coding: utf-8 -*-
import io
p = 'eval/fetch.py'
s = io.open(p, encoding='utf-8').read()
if 'def maas_media_info' not in s:
    add = '''

def maas_media_info(task_url: str, ak: str) -> dict:
    """返回 {unit_type, n_frames, n_media, n_usable, kinds}，用于区分
    「平台没抽到帧」和「这条内容本来就没有可用画面」。"""
    task_id = task_url.rstrip("/").split("/")[-1]
    req = urllib.request.Request(MAAS + "/api/v1/tasks/" + task_id,
                                 headers={"Authorization": "Bearer " + ak,
                                          "User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.loads(r.read().decode())["data"]["result"]
    frames = result.get("frames") or []
    media = result.get("media") or []
    kinds = [m.get("kind") for m in media if isinstance(m, dict)]
    return {"unit_type": result.get("unit_type") or "",
            "n_frames": len(frames),
            "n_media": len(media),
            "kinds": kinds,
            "frame_count": result.get("frame_count")}
'''
    s = s.rstrip() + add
    io.open(p, 'w', encoding='utf-8').write(s)
    print('patched fetch.py')
else:
    print('already')
