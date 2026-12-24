"""Draws the letters that videos use into letters.dat (needs Pillow; only needed if they change)."""
import json, os, zlib
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out, data = {}, b""
for name, file, size in (("big", "DejaVuSans-Bold.ttf", 26), ("small", "DejaVuSans.ttf", 15)):
    f = ImageFont.truetype(file, size)
    up, down = f.getmetrics()
    for n in list(range(32, 127)) + list(range(161, 256)):
        w = max(1, round(f.getlength(chr(n))))
        im = Image.new("L", (w + 2, up + down)); ImageDraw.Draw(im).text((1, 0), chr(n), font=f, fill=255)
        out[name + chr(n)] = [w, w + 2, up + down, len(data)]
        data += im.tobytes()
head = json.dumps(out).encode()
with open(os.path.join(HERE, "letters.dat"), "wb") as f:
    f.write(zlib.compress(len(head).to_bytes(4, "big") + head + data, 9))
