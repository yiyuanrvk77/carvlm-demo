import sys
sys.path.insert(0,'eval')
import violations as V
q='银色理想SUV车头朝向通道，车身位于地下车库通行通道区域内。'
print('type_of:', V._type_of({'type':'单行道或地库违停','subject':'target','frames':[3,4],'quote':q},{}))
ans={'subject':{'present':True,'brand':'理想','brand_evidence':'3','subject_from':'hint'},'facts':[{'type':'单行道或地库违停','subject':'target','frames':[3,4],'quote':q}]}
print('extract:', V.extract(ans))