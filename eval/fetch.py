# -*- coding: utf-8 -*-
"""把视频拉到本地。三条路：直链 / MaaS 任务（要 AK）/ yt-dlp（装了才能用）。"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request

MAAS = os.environ.get("MAAS_BASE", "https://maas.zhiruicx.com")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def _download(url: str, dst: str, timeout: int = 60, min_bytes: int = 100 * 1024) -> bool:
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dst, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        return os.path.getsize(dst) > min_bytes
    except Exception:
        if os.path.exists(dst):
            os.remove(dst)
        return False


def _find_video_url(node, depth=0):
    """在任务详情 JSON 里找出视频地址（不同版本字段名不一致）。"""
    if depth > 6:
        return None
    if isinstance(node, str):
        if node.startswith("http") and any(k in node.lower() for k in (".mp4", "video", "vod")):
            return node
        return None
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, str) and v.startswith("http") and k.lower() in (
                    "video_url", "video", "play_url", "media_url", "url", "src"):
                return v
        for v in node.values():
            got = _find_video_url(v, depth + 1)
            if got:
                return got
    if isinstance(node, list):
        for v in node:
            got = _find_video_url(v, depth + 1)
            if got:
                return got
    return None


def from_maas(task_url: str, ak: str, dst: str) -> bool:
    task_id = task_url.rstrip("/").split("/")[-1]
    req = urllib.request.Request(MAAS + "/api/v1/tasks/" + task_id,
                                 headers={"Authorization": "Bearer " + ak, "User-Agent": UA["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read().decode())
    except Exception as e:
        raise RuntimeError("MaaS 任务详情拉取失败：%s" % e)
    url = _find_video_url(payload)
    if not url:
        sm = (payload.get("data", {}).get("result", {}) or {}).get("source_media") or {}
        vs = sm.get("video_urls") or []
        url = vs[0] if vs else None
    if not url:
        raise RuntimeError("任务详情里没找到视频地址（可能该任务是图文）")
    return _download(url, dst)


MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def from_douyin(url: str, dst: str) -> bool:
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    """抖音：分享页 _ROUTER_DATA 里取 video_id，再拼无水印播放地址。

    不需要登录 cookie；playwm 是带水印版本，play 是同源无水印。
    """
    import re
    m = re.search(r"/video/(\d+)", url) or re.search(r"(\d{15,})", url)
    if not m:
        return False
    vid = m.group(1)
    share = "https://www.iesdouyin.com/share/video/%s/" % vid
    try:
        req = urllib.request.Request(share, headers={"User-Agent": MOBILE_UA})
        html = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
    except Exception:
        return False

    mm = re.search(r"_ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", html, re.S)
    if not mm:
        return False
    try:
        data = json.loads(mm.group(1))
    except Exception:
        return False

    play = []
    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("play_addr", "playAddr") and isinstance(v, dict):
                    play.extend(v.get("url_list") or [])
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(data)
    if not play:
        return False

    # 优先无水印 play，但 play 走的是签名地址，改了 ratio 容易 403；失败就退回原始 playwm
    cands = []
    for u in play[:2]:
        cands.append(u.replace("playwm", "play"))
        cands.append(u)
    for src in cands:
        try:
            req = urllib.request.Request(src, headers={"User-Agent": MOBILE_UA,
                                                       "Referer": "https://www.douyin.com/"})
            with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as out:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            if os.path.getsize(dst) > 100 * 1024:
                return True
        except Exception:
            continue
    if os.path.exists(dst):
        os.remove(dst)
    return False


def from_ytdlp(url: str, dst: str) -> bool:
    import sys as _sys
    exe = os.environ.get("YTDLP")
    cmd = [exe] if exe else [_sys.executable, "-m", "yt_dlp"]
    try:
        subprocess.run(cmd + ["-q", "-f", "mp4/best", "--no-playlist", "-o", dst, url],
                       check=True, capture_output=True, timeout=180)
        return os.path.exists(dst) and os.path.getsize(dst) > 100 * 1024
    except Exception:
        return False


def fetch(case: dict, videos_dir: str, ak: str = "") -> tuple:
    """返回 (path, method)。"""
    os.makedirs(videos_dir, exist_ok=True)
    dst = os.path.join(videos_dir, case["id"] + ".mp4")
    if os.path.exists(dst) and os.path.getsize(dst) > 100 * 1024:
        return dst, "cached"

    url = case.get("url") or ""
    if url.endswith((".mp4", ".mov")) and _download(url, dst):
        return dst, "direct"

    # 优先走 MaaS：任务详情里若带视频地址，直接拿平台的
    if ak and case.get("maas_task"):
        try:
            if from_maas(case["maas_task"], ak, dst):
                return dst, "maas"
        except Exception:
            pass

    if "douyin.com" in url and from_douyin(url, dst):
        return dst, "douyin"

    if from_ytdlp(url, dst):
        return dst, "yt-dlp"

    raise RuntimeError("下载失败：需要 MaaS AK（--maas-ak）或安装 yt-dlp；"
                       "也可以手工把视频放到 " + dst)

def from_maas_video(task_url: str, ak: str, dst: str) -> bool:
    """从任务详情 source_media.video_urls 取视频（平台对视频任务保留原片地址）。

    地址可能带时效签名，过期会 403；失败返回 False，由调用方退回平台直取。
    """
    task_id = task_url.rstrip("/").split("/")[-1]
    req = urllib.request.Request(MAAS + "/api/v1/tasks/" + task_id,
                                 headers={"Authorization": "Bearer " + ak, "User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.loads(r.read().decode())["data"]["result"]
    urls = ((result.get("source_media") or {}).get("video_urls") or [])
    for u in urls[:2]:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA["User-Agent"],
                                                      "Referer": "https://www.douyin.com/"})
            with urllib.request.urlopen(req, timeout=90) as r, open(dst, "wb") as out:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            if os.path.getsize(dst) > 100 * 1024:
                return True
        except Exception:
            continue
    if os.path.exists(dst):
        os.remove(dst)
    return False

def maas_frames(task_url: str, ak: str, outdir: str) -> list:
    """从 MaaS 任务详情下载已抽好的帧图，只取像素。

    当前底座约定：
      - frames 按 frame_index 升序返回，接口硬上限 200 帧；
      - frame_count 是本次返回帧数，不是全片总帧数；
      - frame_index=0 是封面帧；
      - 如需保留原始 frame_index 与 OCR/VLM 对应，请使用 platform_evidence.py。
    """
    import re
    task_id = task_url.rstrip("/").split("/")[-1]
    req = urllib.request.Request(MAAS + "/api/v1/tasks/" + task_id,
                                 headers={"Authorization": "Bearer " + ak, "User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.loads(r.read().decode())["data"]["result"]

    frame_urls = [f.get("url") for f in (result.get("frames") or []) if f.get("url")]
    # 图文帖没有 frames，退到 media 里的图片
    if not frame_urls:
        frame_urls = [m.get("url") for m in (result.get("media") or [])
                      if m.get("url") and m.get("kind") in ("image", "cover")]

    os.makedirs(outdir, exist_ok=True)

    def one(item):
        i, url = item
        dst = os.path.join(outdir, "m_%02d.jpg" % i)
        if os.path.exists(dst) and os.path.getsize(dst) > 8 * 1024:
            return (i, dst)
        if _download(url, dst, timeout=30, min_bytes=8 * 1024):
            return (i, dst)
        return None

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=6) as ex:
        got = list(ex.map(one, list(enumerate(frame_urls))))
    return [g for g in got if g]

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
            "frame_count": result.get("frame_count"),
            "frame_limit": 200,
            "frame_count_is_returned_count": True,
            "frame_index_zero_is_cover": True}
