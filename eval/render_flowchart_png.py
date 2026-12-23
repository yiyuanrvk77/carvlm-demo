# -*- coding: utf-8 -*-
"""Render flowchart-clear-20261223.html to assets/flowchart-20261223.png via headless Chrome CDP.

Prereq: Chrome started with --remote-debugging-port=9225.
"""
import json, os, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "flowchart-clear-20261223.html")
OUT = os.path.join(ROOT, "assets", "flowchart-20261223.png")
CDP = "http://127.0.0.1:9225"


def _post(path, payload):
    req = urllib.request.Request(CDP + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="PUT")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def main():
    tab = _post("/json/new?" + urllib.parse.quote("file:///" + HTML.replace(chr(92), "/")), {})
    ws_url = tab["webSocketDebuggerUrl"]
    try:
        from websocket import create_connection  # type: ignore
    except Exception:
        print("需要 websocket-client：pip install websocket-client")
        return 2
    ws = create_connection(ws_url, timeout=30)
    seq = [0]

    def call(method, params=None):
        seq[0] += 1
        ws.send(json.dumps({"id": seq[0], "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == seq[0]:
                return msg

    time.sleep(1.0)
    metrics = call("Page.getLayoutMetrics")["result"]["cssContentSize"]
    w, h = int(metrics["width"]), int(metrics["height"])
    call("Emulation.setDeviceMetricsOverride",
         {"width": 1700, "height": h, "deviceScaleFactor": 2, "mobile": False})
    time.sleep(0.5)
    shot = call("Page.captureScreenshot",
                {"format": "png", "captureBeyondViewport": True,
                 "clip": {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}})
    data = shot["result"]["data"]
    import base64
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(base64.b64decode(data))
    ws.close()
    print("saved", OUT, os.path.getsize(OUT), "bytes,", w, "x", h)
    return 0


if __name__ == "__main__":
    import urllib.parse
    sys.exit(main())
