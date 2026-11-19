"""crop.py in.png out.png [fx0 fy0 fx1 fy1]  - crop to the drawing's non-white bbox, optionally a fractional sub-window, upscale."""
import sys
from PIL import Image, ImageChops
im = Image.open(sys.argv[1]).convert("RGB")
bg = Image.new("RGB", im.size, (255, 255, 255))
bb = ImageChops.difference(im, bg).getbbox()
im = im.crop(bb)
if len(sys.argv) > 3:
    f = list(map(float, sys.argv[3:7]))
    w, h = im.size
    im = im.crop((int(f[0] * w), int(f[1] * h), int(f[2] * w), int(f[3] * h)))
s = 1800 / im.size[0]
if s > 1.0 or im.size[0] > 1900:
    im = im.resize((1800, int(im.size[1] * s)), Image.LANCZOS)
im.save(sys.argv[2])
print(im.size)
