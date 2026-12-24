import sys; sys.path.insert(0,'eval')
import violations as V
ans={'subject':{'present':True,'brand':'理想','brand_evidence':'1','subject_from':'salient'},'facts':[{'type':'other','subject':'target','frames':[1,2],'quote':'理想SUV横跨在通道上，堵住出入口'}]}
print('raw', V._extract_raw(ans, False, '理想'))
print('PASS_ANCHOR hit', [k for k in V.PASS_ANCHOR if k in '理想SUV横跨在通道上，堵住出入口'])
print('extract', V.extract(ans))
