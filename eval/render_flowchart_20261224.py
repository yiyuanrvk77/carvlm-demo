# -*- coding: utf-8 -*-
"""Render flowchart-clear-20261224.html to assets/flowchart-20261224.png via headless Chrome CDP."""
import base64, json, os, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "flowchart-clear-20261224.html")
OUT = os.path.join(ROOT, "assets", "flowchart-20261224.png")
CDP = "http://127.0.0.1:9333"


def _call(ws, seq, method, params=None):
    seq[0] += 1
    ws.send(json.dumps({"id": seq[0], "method": method, "params": params or {}}))
    while True:
        m = json.loads(ws.recv())
        if m.get('id') == seq[0]:
            return m


def main():
    url = 'file:///' + HTML.replace(chr(92), '/')
    req = urllib.request.Request(CDP + '/json/new?' + urllib.parse.quote(url, safe=''), method='PUT')
    tab = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    from websocket import create_connection
    ws = create_connection(tab['webSocketDebuggerUrl'], timeout=60)
    seq = [0]
    time.sleep(1.5)
    m = _call(ws, seq, 'Page.getLayoutMetrics')
    cs = m['result']['cssContentSize']
    w = int(cs['width']) + 2
    h = int(cs['height']) + 2
    _call(ws, seq, 'Emulation.setDeviceMetricsOverride',
          {'width': w, 'height': h, 'deviceScaleFactor': 2, 'mobile': False})
    time.sleep(1.0)
    m = _call(ws, seq, 'Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True})
    data = m['result']['data']
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'wb') as f:
        f.write(base64.b64decode(data))
    print('saved', OUT, w, 'x', h)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())