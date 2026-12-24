import sys; sys.path.insert(0,'eval')
import violations as V
q='理想SUV横跨在通道上，堵住出入口'
print('block', V._block_evidence(q))
print('type_of', V._type_of({'type':'other','subject':'target','frames':[1,2],'quote':q}, {}))
print('extract', V.extract({'subject':{'present':True,'brand':'理想','brand_evidence':'1','subject_from':'salient'},'facts':[{'type':'other','subject':'target','frames':[1,2],'quote':q}]}, strict_segments=False))
