import glob, io, json, os, sys
sys.path.insert(0,'eval')
from PIL import Image
ids=['b3-059','i-d6bcb9f5','b3-036','i-7637e181','i-b42da35f','b3-063']
os.makedirs('_negverify', exist_ok=True)
for cid in ids:
    ps=sorted(glob.glob('eval/results_neg30/frames/%s/*.jpg' % cid))
    if not ps:
        print(cid,'no frames'); continue
    ims=[Image.open(p).convert('RGB') for p in ps[:6]]
    w=320; h=int(ims[0].height*w/ims[0].width)
    ims=[im.resize((w,h)) for im in ims]
    sheet=Image.new('RGB',(w*3, h*2),(255,255,255))
    for i,im in enumerate(ims[:6]):
        sheet.paste(im,((i%3)*w,(i//3)*h))
    sheet.save('_negverify/%s.jpg' % cid, quality=88)
    print(cid, len(ps), '->', '_negverify/%s.jpg' % cid)