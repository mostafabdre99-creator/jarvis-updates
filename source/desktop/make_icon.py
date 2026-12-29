"""الأيقونة مقتطعة من كرة الواجهة الأصلية نفسها."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent.parent
im = Image.open(root / "frontend/assets/interface.png").convert("RGBA")
cx, cy, r = 671.5, 378, 166
big = im.crop((round(cx - r), round(cy - r), round(cx + r), round(cy + r))).resize((1024, 1024), Image.LANCZOS)
mask = Image.new("L", (1024, 1024), 0)
ImageDraw.Draw(mask).ellipse((4, 4, 1020, 1020), fill=255)
big.putalpha(mask)
out = root / "desktop"
big.resize((512, 512), Image.LANCZOS).save(out / "icon.png")
big.resize((32, 32), Image.LANCZOS).save(out / "icon-tray.png")
big.resize((256, 256), Image.LANCZOS).save(out / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
