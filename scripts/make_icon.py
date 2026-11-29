#!/usr/bin/env python3
"""Draw the integration icon: an outdoor-unit fan with heat waves. Own artwork, no brand marks.

Usage: .venv-dev/bin/python scripts/make_icon.py custom_components/amitime_local/brand
"""
import math, sys
from PIL import Image, ImageDraw

def draw(size, body, accent, fan):
    S = size * 4  # supersample
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = S / 64
    # unit casing
    d.rounded_rectangle([4*u, 10*u, 60*u, 54*u], radius=7*u, fill=body)
    # fan grille
    cx, cy, r = 24*u, 32*u, 16*u
    d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=fan)
    for k in range(3):
        a = math.radians(k * 120 - 90)
        pts = []
        for t in range(0, 41):
            s = t / 40
            ang = a + 1.1 * s
            rad = r * 0.9 * s
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        for t in range(40, -1, -1):
            s = t / 40
            ang = a + 1.1 * s + 0.55 * s
            rad = r * 0.9 * s
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=body)
    d.ellipse([cx-3*u, cy-3*u, cx+3*u, cy+3*u], fill=body)
    # heat waves on the right
    for i, x0 in enumerate((44, 51)):
        pts = [(x0*u + 2.2*u*math.sin(t/20*2*math.pi), (18 + t*28/40)*u) for t in range(41)]
        d.line(pts, fill=accent, width=int(3.2*u), joint="curve")
    return im.resize((size, size), Image.LANCZOS)

out = sys.argv[1]
variants = {
    "": ((33, 105, 168, 255), (240, 110, 40, 255), (210, 230, 245, 255)),
    "dark_": ((120, 180, 230, 255), (255, 140, 70, 255), (30, 45, 60, 255)),
}
for prefix, (body, accent, fan) in variants.items():
    for suffix, size in (("", 256), ("@2x", 512)):
        draw(size, body, accent, fan).save(f"{out}/{prefix}icon{suffix}.png", optimize=True)
