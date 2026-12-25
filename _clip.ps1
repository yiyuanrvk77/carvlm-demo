Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$img=[System.Drawing.Image]::FromFile('C:\Users\jinxi\Documents\deepseek-harness\default-workspace\carvlm-demo\assets\flowchart-20261224.png')
$w=1400; $h=[int]($img.Height*$w/$img.Width)
$bmp=New-Object System.Drawing.Bitmap($w,$h)
$g=[System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode='HighQualityBicubic'
$g.DrawImage($img,0,0,$w,$h)
[System.Windows.Forms.Clipboard]::SetImage($bmp)
'copied ' + $w + 'x' + $h