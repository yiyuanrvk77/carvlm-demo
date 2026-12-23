# -*- coding: utf-8 -*-
"""Small dependency-free dHash utility for frame near-duplicate audits."""
import argparse, json, os
from pathlib import Path
from PIL import Image

def dhash(path, size=8):
    im = Image.open(path).convert("L").resize((size + 1, size))
    px = list(im.getdata())
    bits = 0
    for y in range(size):
        row = px[y * (size + 1):(y + 1) * (size + 1)]
        for x in range(size):
            bits = (bits << 1) | (1 if row[x] > row[x + 1] else 0)
    return bits

def dist(a, b):
    return (a ^ b).bit_count()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--threshold", type=int, default=4)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    root = Path(a.root)
    items = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            try: items.append((str(p), dhash(p)))
            except Exception: pass
    groups = []
    used = set()
    for i in range(len(items)):
        if i in used: continue
        g = [i]
        for j in range(i + 1, len(items)):
            if j in used: continue
            if dist(items[i][1], items[j][1]) <= a.threshold:
                g.append(j); used.add(j)
        if len(g) > 1:
            used.add(i); groups.append([items[k][0] for k in g])
    out = {"root": str(root), "images": len(items), "near_duplicate_groups": len(groups), "groups": groups}
    print(json.dumps({"images": len(items), "near_duplicate_groups": len(groups)}, ensure_ascii=False))
    if a.out: Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__": main()
