import sys
sys.path.insert(0,'eval')
import prompts as P
t=P.build_messages([(1,0.0,'data:image/png;base64,AA')], checklist=True)[1]['content'][0]['text']
i=t.find('check')
print(t[max(0,i-260):i+300])