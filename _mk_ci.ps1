$code = @'
import math
k=4; n=21; z=1.96
p=k/n
den=1+z*z/n
center=(p+z*z/(2*n))/den
half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
print('wilson', round((center-half)*100,1), round((center+half)*100,1))
print('normal', round((p-z*math.sqrt(p*(1-p)/n))*100,1), round((p+z*math.sqrt(p*(1-p)/n))*100,1))
'@
Set-Content -Path '_ci.py' -Value $code -Encoding UTF8