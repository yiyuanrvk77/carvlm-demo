$code = @'
import glob, json, os
from PIL import Image, ImageDraw, ImageFont
rows=[json.loads(l) for l in __import__('io').open('eval/results_neg30/results.jsonl',encoding='utf-8') if l.strip()]
ids=[r['id'] for r in rows]
os.makedirs('_negshots', exist_ok=True)
W, H = 300, 180
per_sheet = 4
try:
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 20)
except Exception:
    font = ImageFont.load_default()
def strip(cid):
    ps = sorted(glob.glob('eval/results_neg30/frames/' + cid + '/*.jpg'))[:5]
    ims = []
    for p in ps:
        im = Image.open(p).convert('RGB')
        r = min(W / im.width, H / im.height)
        im = im.resize((max(1,int(im.width*r)), max(1,int(im.height*r))))
        canvas = Image.new('RGB', (W, H), (245,246,248))
        canvas.paste(im, ((W-im.width)//2, (H-im.height)//2))
        ims.append(canvas)
    while len(ims) < 5:
        ims.append(Image.new('RGB', (W, H), (235,238,243)))
    sheet = Image.new('RGB', (W*5, H+26), (255,255,255))
    for i, im in enumerate(ims):
        sheet.paste(im, (i*W, 26))
    d = ImageDraw.Draw(sheet)
    d.rectangle([0,0,W*5,26], fill=(22,93,255))
    d.text((6,3), cid + '  (' + str(len(ps)) + ' frames)', fill=(255,255,255), font=font)
    return sheet
sheets = []
for k in range(0, len(ids), per_sheet):
    grp = ids[k:k+per_sheet]
    strips = [strip(c) for c in grp]
    total_h = sum(s.height for s in strips)
    out = Image.new('RGB', (W*5, total_h), (255,255,255))
    y = 0
    for s in strips:
        out.paste(s, (0, y)); y += s.height
    fn = '_negshots/sheet_%02d.jpg' % (k // per_sheet + 1)
    out.save(fn, quality=82)
    sheets.append(fn)
print(json.dumps(sheets))
'@
Set-Content -Path '_mksheets.py' -Value $code -Encoding UTF8