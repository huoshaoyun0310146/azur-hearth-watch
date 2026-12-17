"""生成“蓝原家园守望舱”原创图标（圆角渐变底 + 守望塔/暖窗/星与信号弧）。"""
from PIL import Image, ImageDraw, ImageFilter
import os, math

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'assets')
os.makedirs(OUT, exist_ok=True)

S = 1024
img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
# vertical gradient rounded square
grad = Image.new('RGB', (S, S))
gd = ImageDraw.Draw(grad)
c1 = (9, 24, 43)   # midnight
c2 = (13, 92, 110) # deep teal
for y in range(S):
    t = y / (S - 1)
    r = int(c1[0] * (1 - t) + c2[0] * t)
    g = int(c1[1] * (1 - t) + c2[1] * t)
    b = int(c1[2] * (1 - t) + c2[2] * t)
    gd.line([(0, y), (S, y)], fill=(r, g, b))
mask = Image.new('L', (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([28, 28, S - 28, S - 28], radius=210, fill=255)
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
# subtle concentric arcs (radar / watch)
for i, rad in enumerate((300, 380, 460)):
    d.arc([S // 2 - rad, S // 2 - rad + 20, S // 2 + rad, S // 2 + rad + 20], 205, 335, fill=(94, 234, 212, 70 - i * 15), width=10)
# golden halo ring
d.ellipse([232, 262, 792, 822], outline=(251, 191, 36, 255), width=26)
d.ellipse([292, 322, 732, 762], outline=(251, 191, 36, 90), width=8)
# watchtower / hearth house silhouette
d.polygon([(512, 372), (704, 512), (676, 512), (676, 700), (348, 700), (348, 512), (320, 512)], fill=(244, 250, 252, 255))
# roof shading
d.polygon([(512, 372), (704, 512), (512, 512)], fill=(214, 232, 238, 255))
# warm window (hearth light)
d.rounded_rectangle([462, 552, 562, 652], radius=22, fill=(251, 146, 60, 255))
d.rounded_rectangle([478, 568, 546, 636], radius=14, fill=(254, 240, 138, 255))
# door
d.rounded_rectangle([486, 628, 538, 700], radius=12, fill=(31, 64, 86, 255))
# sprout leaves
d.ellipse([690, 560, 786, 620], fill=(74, 222, 128, 255))
d.ellipse([760, 520, 820, 600], fill=(134, 239, 172, 255))
d.line([(706, 640), (706, 700)], fill=(34, 197, 94, 255), width=14)
# star (星彩)
def star(cx, cy, r, col):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.42
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=col)
star(742, 240, 86, (253, 224, 71, 255))
star(250, 250, 46, (125, 211, 252, 255))
star(806, 404, 34, (94, 234, 212, 255))
# small signal dots
for x, y, r, c in ((196, 430, 16, (94, 234, 212, 255)), (828, 640, 14, (251, 191, 36, 255)), (250, 760, 12, (125, 211, 252, 255))):
    d.ellipse([x - r, y - r, x + r, y + r], fill=c)
# highlight line
d.arc([48, 48, S - 48, S - 48], 200, 300, fill=(255, 255, 255, 40), width=14)
img.save(os.path.join(OUT, 'icon.png'))
ico = img.resize((256, 256), Image.LANCZOS)
ico.save(os.path.join(OUT, 'icon.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
sm = img.resize((128, 128), Image.LANCZOS)
sm.save(os.path.join(OUT, 'icon_128.png'))
print('icon written:', os.path.join(OUT, 'icon.png'))