#!/usr/bin/env python3
"""ASTRAL AGE - One Minute of Star Magic.

Renders a 64-second vertical 80s New Age space-magic pilot entirely in code:
original hooded traveller, chrome ringed planet, crystal stair, geometry
temple, star-serpent, portal gate, floating-island city, finale. Eight
8-second shots, slow camera drift, particles, grain. Original synth pad +
arpeggio score generated with numpy. No borrowed assets of any kind.

Run: python3 make_video.py   (writes video.mp4 beside this file)
Needs: Pillow, numpy, ffmpeg on PATH.
"""
import math
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 24
DUR = 64
SHOT = 8
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
rng = np.random.default_rng(1984)

# palette: pastel pink / teal / violet, chrome, gold
INK = (16, 10, 38)
VIOLET = (58, 32, 110)
MAGENTA = (196, 84, 160)
PINK = (255, 170, 205)
PEACH = (255, 205, 160)
TEAL = (38, 190, 190)
DEEP_TEAL = (10, 74, 92)
GOLD = (255, 205, 92)
CREAM = (255, 244, 214)
CHROME_HI = (245, 250, 255)
CHROME_LO = (96, 120, 180)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, stops):
    """Vertical gradient image from [(pos0..1, color), ...]."""
    ys = np.linspace(0, 1, h)
    cols = np.zeros((h, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (ys >= p0) & (ys <= p1)
        t = (ys[m] - p0) / max(p1 - p0, 1e-6)
        for i in range(3):
            cols[m, i] = c0[i] + (c1[i] - c0[i]) * t
    cols[ys < stops[0][0]] = stops[0][1]
    cols[ys > stops[-1][0]] = stops[-1][1]
    arr = np.repeat(cols[:, None, :], w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def glow_sprite(radius, color, power=2.2):
    d = radius * 2
    y, x = np.mgrid[0:d, 0:d]
    dist = np.sqrt((x - radius) ** 2 + (y - radius) ** 2) / radius
    a = np.clip(1 - dist, 0, 1) ** power
    arr = np.zeros((d, d, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


GLOWS = {}


def paste_glow(img, cx, cy, radius, color, alpha=1.0):
    key = (radius, color)
    if key not in GLOWS:
        GLOWS[key] = glow_sprite(radius, color)
    spr = GLOWS[key]
    if alpha < 1.0:
        spr = spr.copy()
        spr.putalpha(spr.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(spr, (int(cx - radius), int(cy - radius)))


def stars(img, n, seed, ymax=None, bright=255):
    r = np.random.default_rng(seed)
    d = ImageDraw.Draw(img, "RGBA")
    ymax = ymax or H
    for _ in range(n):
        x, y = r.uniform(0, W), r.uniform(0, ymax)
        s = r.choice([1, 1, 1, 2, 2, 3])
        a = int(r.uniform(90, bright))
        tint = [(255, 255, 255), (200, 240, 255), (255, 225, 240)][int(r.integers(3))]
        d.ellipse([x - s, y - s, x + s, y + s], fill=tint + (a,))
        if s == 3:
            d.line([x - 9, y, x + 9, y], fill=tint + (a // 2,), width=1)
            d.line([x, y - 9, x, y + 9], fill=tint + (a // 2,), width=1)


def nebula(img, blobs, seed):
    """Airbrush nebula: blurred coloured ellipses, screened in."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = np.random.default_rng(seed)
    for cx, cy, rx, ry, color, alpha in blobs:
        for _ in range(26):
            ox, oy = r.normal(0, rx / 2.4), r.normal(0, ry / 2.4)
            rr = r.uniform(0.25, 0.7)
            d.ellipse([cx + ox - rx * rr, cy + oy - ry * rr,
                       cx + ox + rx * rr, cy + oy + ry * rr],
                      fill=color + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(70))
    img.alpha_composite(layer)


def planet(img, cx, cy, rad, c_top, c_mid, c_bot, ring=True, ring_tilt=0.32):
    """Chrome-banded ringed planet with terminator shading."""
    d = ImageDraw.Draw(img, "RGBA")
    if ring:
        for i, (rw, col, wd) in enumerate([
                (2.05, (255, 190, 220, 120), 26), (1.88, (170, 235, 255, 170), 34),
                (1.68, (255, 230, 180, 200), 22), (1.52, (220, 200, 255, 160), 16)]):
            box = [cx - rad * rw, cy - rad * rw * ring_tilt,
                   cx + rad * rw, cy + rad * rw * ring_tilt]
            d.arc(box, 180, 360, fill=col, width=wd)  # back half
    # sphere with horizontal chrome bands
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    inside = dist <= rad
    band = (yy - (cy - rad)) / (2 * rad)
    arr = np.array(img.convert("RGB")).astype(float)
    stops = [(0.0, c_top), (0.38, c_mid), (0.55, CHROME_HI), (0.62, c_mid),
             (0.85, c_bot), (1.0, INK)]
    col = np.zeros((H, W, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (band >= p0) & (band <= p1)
        t = np.clip((band[m] - p0) / (p1 - p0), 0, 1)
        for i in range(3):
            col[..., i][m] = c0[i] + (c1[i] - c0[i]) * t
    # airbrush band wobble + terminator (light from upper left)
    wob = np.sin((yy + 26 * np.sin(xx / 190.0)) / 46.0) * 14
    light = np.clip(1.15 - dist / rad * 0.55
                    - np.clip((xx - cx) / rad, -1, 1) * 0.28, 0.25, 1.2)
    col = np.clip((col + wob[..., None]) * light[..., None], 0, 255)
    arr[inside] = col[inside]
    img.paste(Image.fromarray(arr.astype(np.uint8)), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
              outline=(255, 240, 255, 140), width=3)
    if ring:
        for rw, colr, wd in [(2.05, (255, 190, 220, 150), 26),
                              (1.88, (170, 235, 255, 200), 34),
                              (1.68, (255, 230, 180, 230), 22),
                              (1.52, (220, 200, 255, 190), 16)]:
            box = [cx - rad * rw, cy - rad * rw * ring_tilt,
                   cx + rad * rw, cy + rad * rw * ring_tilt]
            d.arc(box, 8, 172, fill=colr, width=wd)  # front half
    paste_glow(img, cx - rad * 0.55, cy - rad * 0.6, int(rad * 0.85),
               (255, 220, 240), 0.35)


def chrome_text(img, text, cx, cy, size, tracking=14, font_path=FONT_BOLD):
    font = ImageFont.truetype(font_path, size)
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    mask = Image.new("L", (int(total) + 8, size + 30), 0)
    md = ImageDraw.Draw(mask)
    x = 4
    for ch, wch in zip(text, widths):
        md.text((x, 6), ch, font=font, fill=255)
        x += wch + tracking
    grad = vgrad(mask.width, mask.height,
                 [(0, CHROME_HI), (0.42, (190, 225, 255)), (0.52, (70, 90, 150)),
                  (0.62, PINK), (0.8, (255, 230, 190)), (1, CHROME_LO)])
    shadow = Image.new("RGBA", mask.size, (8, 4, 30, 0))
    shadow.putalpha(mask.point(lambda v: int(v * 0.85)))
    img.alpha_composite(shadow, (int(cx - total / 2) + 5, int(cy) + 7))
    layer = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    layer.paste(grad, (0, 0), mask)
    img.alpha_composite(layer, (int(cx - total / 2), int(cy)))
    return total


def sigil(img, cx, cy, rad, t, color=GOLD, alpha=200):
    """Rotating magic circle: rings, ticks, inner polygon, runes as dots."""
    d = ImageDraw.Draw(img, "RGBA")
    col = color + (alpha,)
    for rr, wd in [(rad, 4), (rad * 0.86, 2), (rad * 0.62, 3)]:
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=wd)
    for i in range(24):
        a = t * 0.25 + i * math.tau / 24
        r0, r1 = rad * 0.86, rad * (0.97 if i % 2 else 0.92)
        d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a),
                cx + r1 * math.cos(a), cy + r1 * math.sin(a)], fill=col, width=3)
    pts = []
    for i in range(7):
        a = -t * 0.18 + i * math.tau / 7 - math.pi / 2
        pts.append((cx + rad * 0.62 * math.cos(a), cy + rad * 0.62 * math.sin(a)))
    d.line(pts + [pts[0]], fill=col, width=3)
    for i in range(12):
        a = t * 0.4 + i * math.tau / 12
        x, y = cx + rad * 0.74 * math.cos(a), cy + rad * 0.74 * math.sin(a)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=col)


def traveller(img, cx, feet_y, height, t, staff_side=1, cast=0.0, rim=PINK):
    """The lead: hooded traveller, deep teal cloak, gold crescent mask,
    staff with glowing orb. Same silhouette and colours in every shot."""
    s = height / 100.0
    bob = math.sin(t * 1.4) * 4 * s
    feet_y += bob
    d = ImageDraw.Draw(img, "RGBA")
    cloak = (12, 66, 84)
    cloak_dark = (7, 38, 56)
    # staff behind body
    sx = cx + staff_side * 30 * s
    orb_y = feet_y - 92 * s
    d.line([sx, feet_y - 2 * s, sx, orb_y], fill=(60, 42, 30, 255), width=max(3, int(3.4 * s)))
    paste_glow(img, sx, orb_y, int(30 * s), (120, 240, 255),
               0.75 + 0.25 * math.sin(t * 3.0))
    d.ellipse([sx - 8 * s, orb_y - 8 * s, sx + 8 * s, orb_y + 8 * s],
              fill=(190, 250, 255, 255))
    d.ellipse([sx - 8 * s, orb_y - 8 * s, sx + 8 * s, orb_y + 8 * s],
              outline=GOLD + (255,), width=max(2, int(2 * s)))
    # crescent finial around orb
    d.arc([sx - 14 * s, orb_y - 14 * s, sx + 14 * s, orb_y + 14 * s],
          -60, 130, fill=GOLD + (255,), width=max(2, int(2.6 * s)))
    # cloak: flowing bell silhouette with wind sway
    sway = math.sin(t * 0.9) * 5 * s
    pts = []
    for i in range(21):  # left edge top->bottom
        u = i / 20
        wdt = (7 + 30 * u ** 1.35) * s
        pts.append((cx - wdt + sway * u * u, feet_y - height + 16 * s + u * (height - 16 * s)))
    for i in range(20, -1, -1):  # right edge bottom->top
        u = i / 20
        wdt = (7 + 30 * u ** 1.35) * s
        pts.append((cx + wdt + sway * u * u, feet_y - height + 16 * s + u * (height - 16 * s)))
    d.polygon(pts, fill=cloak + (255,))
    # inner shading + gold hem trim
    inner = [(cx + (px - cx) * 0.62, py) for px, py in pts]
    d.polygon(inner, fill=cloak_dark + (160,))
    hem = [(cx - 36 * s + sway, feet_y - 3 * s), (cx, feet_y - 9 * s),
           (cx + 36 * s + sway, feet_y - 3 * s)]
    d.line(hem, fill=GOLD + (230,), width=max(2, int(2.4 * s)))
    # rim light on one edge
    edge = [(cx + (7 + 30 * (i / 20) ** 1.35) * s + sway * (i / 20) ** 2,
             feet_y - height + 16 * s + (i / 20) * (height - 16 * s)) for i in range(21)]
    d.line(edge, fill=rim + (200,), width=max(2, int(2.2 * s)))
    # chest sigil: gold crescent + star
    gy = feet_y - 62 * s
    d.arc([cx - 9 * s, gy - 9 * s, cx + 9 * s, gy + 9 * s], 55, 305,
          fill=GOLD + (255,), width=max(2, int(2.6 * s)))
    paste_glow(img, cx + 4 * s, gy, int(11 * s), GOLD, 0.8)
    # arm to staff (or raised casting arm)
    sh_y = feet_y - 74 * s
    if cast > 0:
        hx = cx + staff_side * (26 + 16 * cast) * s
        hy = sh_y - 30 * cast * s
        paste_glow(img, hx, hy, int(26 * s), (255, 190, 230), 0.9)
    else:
        hx, hy = sx, feet_y - 58 * s
    d.line([cx + staff_side * 10 * s, sh_y, hx, hy], fill=cloak + (255,),
           width=max(4, int(7 * s)))
    d.ellipse([hx - 4 * s, hy - 4 * s, hx + 4 * s, hy + 4 * s],
              fill=(238, 205, 175, 255))
    # hood + shadowed face + crescent mask + glowing eyes
    hy0 = feet_y - height
    d.ellipse([cx - 17 * s, hy0, cx + 17 * s, hy0 + 38 * s], fill=cloak + (255,))
    d.ellipse([cx - 17 * s, hy0, cx + 17 * s, hy0 + 38 * s],
              outline=rim + (170,), width=max(2, int(2 * s)))
    d.ellipse([cx - 11.5 * s, hy0 + 7 * s, cx + 11.5 * s, hy0 + 33 * s],
              fill=(10, 8, 26, 255))
    # gold crescent mask across brow
    d.arc([cx - 10 * s, hy0 + 1 * s, cx + 10 * s, hy0 + 19 * s], 20, 160,
          fill=GOLD + (255,), width=max(2, int(2.4 * s)))
    for ex in (-5.2, 5.2):
        paste_glow(img, cx + ex * s, hy0 + 22 * s, int(5 * s), (140, 245, 255), 0.95)
        d.ellipse([cx + ex * s - 1.9 * s, hy0 + 22 * s - 1.9 * s,
                   cx + ex * s + 1.9 * s, hy0 + 22 * s + 1.9 * s],
                  fill=(225, 252, 255, 255))
    # scarf tails
    for k, ph in enumerate((0.0, 1.7)):
        pts2 = []
        for i in range(9):
            u = i / 8
            pts2.append((cx - (10 + 26 * u) * s,
                         feet_y - 76 * s + (16 * u + 6 * math.sin(t * 2.2 + ph + u * 5)) * s))
        d.line(pts2, fill=(214, 92, 140, 235), width=max(3, int((6 - k * 2) * s)))


def grid_horizon(img, horizon_y, t, color=(255, 120, 220)):
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(15):
        y = horizon_y + (i / 14) ** 2.1 * (H - horizon_y)
        d.line([0, y, W, y], fill=color + (120,), width=2)
    for i in range(-14, 15):
        x0 = W / 2 + i * 46
        x1 = W / 2 + i * 340
        d.line([x0, horizon_y, x1, H], fill=color + (110,), width=2)
    d.line([0, horizon_y, W, horizon_y], fill=(255, 220, 250, 220), width=3)


def crystal(img, cx, base_y, hgt, wdt, color, t=0.0):
    d = ImageDraw.Draw(img, "RGBA")
    sway = math.sin(t + cx) * 3
    tip = (cx + sway, base_y - hgt)
    left = (cx - wdt, base_y)
    right = (cx + wdt, base_y)
    mid = (cx + sway * 0.4, base_y - hgt * 0.42)
    d.polygon([left, tip, mid], fill=lerp(color, (255, 255, 255), 0.45) + (235,))
    d.polygon([mid, tip, right], fill=color + (235,))
    d.line([tip, mid], fill=(255, 255, 255, 220), width=3)
    paste_glow(img, tip[0], tip[1], int(wdt * 1.5), color, 0.55)


def tetra(img, cx, cy, rad, t, color=(190, 240, 255)):
    d = ImageDraw.Draw(img, "RGBA")
    verts = []
    for i in range(3):
        a = t * 0.6 + i * math.tau / 3 - math.pi / 2
        verts.append((cx + rad * math.cos(a), cy + rad * 0.9 * math.sin(a)))
    centre = (cx, cy + rad * 0.08)
    for v in verts:
        d.line([centre, v], fill=color + (220,), width=3)
    d.line(verts + [verts[0]], fill=color + (255,), width=4)
    paste_glow(img, cx, cy, int(rad * 0.9), color, 0.4)


def particles(img, t, seed, n=90, color=(255, 235, 200), rise=26):
    r = np.random.default_rng(seed)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(n):
        x0, y0, sp, ph = r.uniform(0, W), r.uniform(0, H), r.uniform(0.4, 1.3), r.uniform(0, 9)
        x = (x0 + math.sin(t * sp + ph) * 22) % W
        y = (y0 - t * rise * sp) % H
        s = r.uniform(1.2, 3.6)
        a = int(120 + 110 * math.sin(t * 2 * sp + ph))
        d.ellipse([x - s, y - s, x + s, y + s], fill=color + (max(a, 30),))


def vignette_grain(base):
    y, x = np.mgrid[0:H, 0:W]
    dist = np.sqrt(((x - W / 2) / (W * 0.72)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2)
    vig = np.clip(1 - 0.42 * np.clip(dist - 0.55, 0, 1) ** 2, 0.55, 1)
    return vig


VIG = vignette_grain(None)


def bg_shot(n):
    """Pre-rendered static layer per shot (RGBA, full frame)."""
    if n == 1:  # opening: chrome ringed planet over grid horizon
        img = vgrad(W, H, [(0, (12, 8, 44)), (0.45, (52, 30, 104)),
                           (0.72, (150, 70, 150)), (0.86, (255, 160, 170)),
                           (1, (30, 16, 70))]).convert("RGBA")
        nebula(img, [(240, 420, 420, 300, MAGENTA, 42), (860, 300, 380, 280, TEAL, 36),
                     (540, 900, 520, 300, VIOLET, 40)], 11)
        stars(img, 420, 12, ymax=1250)
        planet(img, 540, 620, 330, (255, 205, 225), (150, 130, 220), (40, 90, 140))
        grid_horizon(img, 1330, 0)
        return img
    if n == 2:  # crystal staircase through nebula sea
        img = vgrad(W, H, [(0, (10, 20, 58)), (0.5, (26, 70, 110)),
                           (0.8, (90, 60, 150)), (1, (24, 18, 64))]).convert("RGBA")
        nebula(img, [(300, 600, 480, 380, TEAL, 44), (820, 1000, 460, 360, MAGENTA, 40),
                     (420, 1500, 520, 320, (90, 140, 255), 36)], 21)
        stars(img, 520, 22)
        planet(img, 880, 300, 120, (200, 240, 255), (120, 170, 230), (30, 70, 120))
        return img
    if n == 3:  # chrome geometry temple
        img = vgrad(W, H, [(0, (16, 10, 52)), (0.55, (66, 36, 118)),
                           (0.85, (170, 90, 160)), (1, (36, 20, 78))]).convert("RGBA")
        nebula(img, [(540, 520, 560, 420, (120, 90, 220), 42),
                     (200, 1200, 380, 300, TEAL, 30)], 31)
        stars(img, 380, 32, ymax=1300)
        d = ImageDraw.Draw(img, "RGBA")
        # temple: stepped pyramid + chrome pillars + glowing doorway
        for i in range(6):
            wdt = 880 - i * 118
            y = 1560 - i * 92
            d.rectangle([540 - wdt / 2, y - 92, 540 + wdt / 2, y],
                        fill=lerp((52, 44, 96), (140, 120, 190), i / 6) + (255,))
            d.line([540 - wdt / 2, y - 92, 540 + wdt / 2, y - 92],
                   fill=(255, 220, 240, 200), width=3)
        for px in (150, 300, 780, 930):
            d.rectangle([px - 34, 760, px + 34, 1560], fill=(70, 80, 140, 255))
            d.rectangle([px - 34, 760, px - 8, 1560], fill=(215, 235, 255, 255))
            d.rectangle([px - 48, 716, px + 48, 762], fill=GOLD + (255,))
        d.polygon([(540, 880), (660, 1560), (420, 1560)], fill=(255, 190, 120, 255))
        d.polygon([(540, 960), (622, 1560), (458, 1560)], fill=(255, 240, 205, 255))
        paste_glow(img, 540, 1250, 380, (255, 190, 120), 0.5)
        grid_horizon(img, 1560, 0, color=(120, 230, 255))
        return img
    if n == 4:  # close-up: face, crescent mask, star map
        img = vgrad(W, H, [(0, (8, 14, 48)), (0.6, (30, 44, 104)),
                           (1, (70, 34, 110))]).convert("RGBA")
        nebula(img, [(220, 420, 420, 360, MAGENTA, 40), (880, 700, 400, 340, TEAL, 38),
                     (540, 1500, 560, 360, VIOLET, 42)], 41)
        stars(img, 620, 42)
        # constellation lines
        r = np.random.default_rng(43)
        d = ImageDraw.Draw(img, "RGBA")
        for cx, cy in [(210, 330), (870, 420), (180, 1250), (900, 1330)]:
            pts = [(cx + r.normal(0, 90), cy + r.normal(0, 90)) for _ in range(6)]
            d.line(pts, fill=(170, 230, 255, 150), width=2)
            for px, py in pts:
                d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 255, 255, 255))
                paste_glow(img, px, py, 26, (170, 230, 255), 0.7)
        return img
    if n == 5:  # star-serpent encounter
        img = vgrad(W, H, [(0, (10, 26, 62)), (0.5, (24, 84, 104)),
                           (0.82, (96, 70, 160)), (1, (26, 20, 70))]).convert("RGBA")
        nebula(img, [(820, 460, 460, 340, (70, 220, 200), 40),
                     (240, 1050, 440, 340, MAGENTA, 38)], 51)
        stars(img, 480, 52)
        planet(img, 190, 280, 105, (255, 220, 190), (230, 150, 170), (90, 60, 130))
        return img
    if n == 6:  # portal gate
        img = vgrad(W, H, [(0, (14, 8, 46)), (0.5, (58, 30, 110)),
                           (0.84, (160, 76, 150)), (1, (30, 16, 68))]).convert("RGBA")
        nebula(img, [(540, 760, 600, 520, (150, 90, 230), 44),
                     (180, 1400, 380, 280, TEAL, 32)], 61)
        stars(img, 420, 62, ymax=1400)
        # broken stone ring gate
        d = ImageDraw.Draw(img, "RGBA")
        for i in range(28):
            a = i * math.tau / 28
            if i in (6, 7, 20):
                continue
            x, y = 540 + 400 * math.cos(a), 800 + 470 * math.sin(a)
            d.ellipse([x - 44, y - 44, x + 44, y + 44], fill=(64, 58, 118, 255))
            d.ellipse([x - 44, y - 44, x + 44, y + 44],
                      outline=(255, 215, 245, 160), width=3)
        paste_glow(img, 540, 800, 430, (255, 170, 230), 0.55)
        paste_glow(img, 540, 800, 260, (255, 240, 210), 0.8)
        grid_horizon(img, 1520, 0)
        return img
    if n == 7:  # floating-island cosmic city, pastel dawn
        img = vgrad(W, H, [(0, (70, 60, 150)), (0.42, (210, 130, 190)),
                           (0.68, (255, 190, 165)), (1, (90, 60, 140))]).convert("RGBA")
        nebula(img, [(300, 420, 440, 300, PINK, 36), (840, 760, 400, 300, (140, 220, 255), 32)], 71)
        stars(img, 240, 72, ymax=800, bright=190)
        planet(img, 830, 330, 150, (255, 230, 210), (240, 170, 190), (110, 80, 150))
        # big dawn sun disc with bands
        d = ImageDraw.Draw(img, "RGBA")
        for i in range(9):
            y = 980 + i * 46
            wdt = math.sqrt(max(340 ** 2 - (y - 1180) ** 2, 0))
            d.rectangle([300 - wdt, y, 300 + wdt, y + 30],
                        fill=lerp((255, 214, 150), (255, 140, 180), i / 9) + (235,))
        return img
    # 8 finale: cliff, ringed planet, sigil burst
    img = vgrad(W, H, [(0, (10, 8, 42)), (0.42, (48, 30, 104)),
                       (0.7, (150, 74, 156)), (0.88, (255, 170, 175)),
                       (1, (28, 16, 66))]).convert("RGBA")
    nebula(img, [(260, 380, 440, 320, MAGENTA, 44), (860, 640, 420, 320, TEAL, 36),
                 (540, 1050, 560, 320, VIOLET, 40)], 81)
    stars(img, 520, 82, ymax=1350)
    planet(img, 540, 560, 300, (255, 215, 230), (160, 140, 230), (36, 86, 140))
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, 1920), (0, 1620), (330, 1500), (640, 1560), (1080, 1460),
               (1080, 1920)], fill=(18, 14, 48, 255))
    d.line([(0, 1620), (330, 1500), (640, 1560), (1080, 1460)],
           fill=(255, 190, 220, 220), width=4)
    return img


BGS = {n: bg_shot(n) for n in range(1, 9)}


def island(img, cx, cy, scale, t, seed):
    d = ImageDraw.Draw(img, "RGBA")
    bob = math.sin(t * 0.7 + seed) * 10
    cy += bob
    # rock cone
    d.polygon([(cx - 150 * scale, cy), (cx + 150 * scale, cy),
               (cx + 30 * scale, cy + 190 * scale), (cx - 60 * scale, cy + 150 * scale)],
              fill=(74, 60, 118, 255))
    d.polygon([(cx - 150 * scale, cy), (cx, cy), (cx - 60 * scale, cy + 150 * scale)],
              fill=(104, 88, 152, 255))
    d.ellipse([cx - 165 * scale, cy - 26 * scale, cx + 165 * scale, cy + 26 * scale],
              fill=(96, 200, 170, 255))
    # chrome domes + spires + lit windows
    r = np.random.default_rng(seed)
    for bx in np.linspace(-110, 110, 5):
        bh = r.uniform(95, 245) * scale
        bw = r.uniform(34, 56) * scale
        x = cx + bx * scale
        d.rectangle([x - bw / 2, cy - bh, x + bw / 2, cy], fill=(226, 238, 252, 255))
        d.rectangle([x, cy - bh, x + bw / 2, cy], fill=(150, 170, 220, 255))
        d.polygon([(x - bw / 2 - 6, cy - bh), (x + bw / 2 + 6, cy - bh), (x, cy - bh - 52 * scale)],
                  fill=GOLD + (255,))
        for wy in np.linspace(cy - bh + 22 * scale, cy - 24 * scale, 4):
            d.rectangle([x - 6 * scale, wy, x + 6 * scale, wy + 10 * scale],
                        fill=(255, 220, 130, 255))
    paste_glow(img, cx, cy - 60 * scale, int(150 * scale), (255, 210, 170), 0.35)


def serpent(img, t):
    """Original star-serpent: undulating chrome-teal body, fins, horned head."""
    d = ImageDraw.Draw(img, "RGBA")
    pts = []
    for i in range(61):
        u = i / 60
        x = 30 + u * 740
        y = 760 + math.sin(u * 5.2 - t * 1.6) * 190 - u * 260
        pts.append((x, y))
    for i in range(len(pts) - 1):
        u = i / len(pts)
        wdt = 14 + 74 * math.sin(math.pi * min(u * 1.15, 1)) ** 0.8
        col = lerp((16, 110, 120), (120, 230, 215), u)
        d.line([pts[i], pts[i + 1]], fill=col + (255,), width=int(wdt))
        if i % 4 == 0:  # dorsal fin
            x, y = pts[i]
            d.polygon([(x - 16, y - wdt / 2), (x + 20, y - wdt / 2 - 58),
                       (x + 34, y - wdt / 2 + 8)], fill=(255, 150, 205, 220))
        if i % 5 == 0:  # belly light spots
            x, y = pts[i]
            paste_glow(img, x, y + wdt * 0.22, 26, (255, 230, 160), 0.8)
    hx, hy = pts[-1]
    paste_glow(img, hx, hy, 150, (140, 245, 230), 0.6)
    d.ellipse([hx - 78, hy - 62, hx + 92, hy + 62], fill=(28, 150, 150, 255))
    d.polygon([(hx + 60, hy - 30), (hx + 168, hy + 6), (hx + 58, hy + 44)],
              fill=(20, 120, 128, 255))  # snout
    for sgn in (-1, 1):  # horns
        d.polygon([(hx - 30, hy + sgn * 48), (hx - 128, hy + sgn * 108),
                   (hx + 6, hy + sgn * 66)], fill=GOLD + (255,))
    d.ellipse([hx + 18, hy - 34, hx + 52, hy - 2], fill=(255, 240, 190, 255))
    d.ellipse([hx + 30, hy - 26, hx + 42, hy - 10], fill=(16, 20, 40, 255))
    for i in range(5):  # whisker ribbons
        d.line([(hx + 140, hy + 18), (hx + 230 + 30 * math.sin(t * 3 + i),
                hy + 70 + i * 26)], fill=(255, 190, 225, 200), width=5)


def frame(shot, lt):
    """One frame: shot 1..8, lt local time 0..8s. Slow push-in each shot."""
    img = BGS[shot].copy()
    zoom = 1.0 + 0.045 * (lt / SHOT)
    if shot == 1:
        sigil(img, 540, 620, 430, lt, color=(255, 210, 240), alpha=90)
        particles(img, lt, 101, 70)
        traveller(img, 540, 1620, 560, lt)
        paste_glow(img, 540, 1620, 300, (255, 150, 210), 0.35)
        chrome_text(img, "ASTRAL AGE", 540, 1660, 118, tracking=16)
        chrome_text(img, "ONE MINUTE OF STAR MAGIC", 540, 1812, 40, tracking=10,
                    font_path=FONT_SERIF)
    elif shot == 2:
        d = ImageDraw.Draw(img, "RGBA")
        # crystal stair ascending right, traveller mid-stair
        for i in range(9):
            x = 120 + i * 104
            y = 1640 - i * 118
            d.polygon([(x - 86, y), (x + 86, y), (x + 40, y + 74), (x - 40, y + 74)],
                      fill=lerp((90, 200, 230), (255, 190, 230), i / 9) + (240,))
            d.line([x - 86, y, x + 86, y], fill=(255, 255, 255, 230), width=4)
            crystal(img, x - 96, y + 130, 210 + (i % 3) * 90, 44,
                    (110, 220, 245) if i % 2 else (255, 160, 220), lt + i)
        crystal(img, 950, 760, 420, 84, (150, 240, 255), lt)
        sigil(img, 855, 470, 190, lt, alpha=170)
        particles(img, lt, 102, 110)
        traveller(img, 610, 1172, 470, lt)
    elif shot == 3:
        sigil(img, 540, 560, 330, lt, alpha=215)
        paste_glow(img, 540, 560, 330, GOLD, 0.4)
        for i, (x, y, r) in enumerate([(215, 430, 92), (865, 400, 110),
                                       (300, 900, 66), (800, 930, 76), (540, 250, 58)]):
            tetra(img, x, y + math.sin(lt * 1.1 + i * 2) * 18, r, lt + i * 1.3)
        tetra(img, 540, 560, 118, lt * 0.8)
        particles(img, lt, 103, 90, color=(255, 225, 170))
        traveller(img, 540, 1610, 520, lt)
    elif shot == 4:
        # giant close-up of the lead: reuse traveller at huge scale, cropped
        sigil(img, 540, 760, 470, lt, color=(170, 235, 255), alpha=120)
        particles(img, lt, 104, 80)
        traveller(img, 540, 2050, 1500, lt)
        chrome_text(img, "THE STARWARDEN", 540, 1760, 64, tracking=12,
                    font_path=FONT_SERIF)
    elif shot == 5:
        serpent(img, lt)
        # crystal shore
        for i, x in enumerate(range(40, 1080, 130)):
            crystal(img, x, 1930, 240 + (i % 4) * 110, 62,
                    (90, 210, 240) if i % 2 else (200, 140, 255), lt + i)
        sigil(img, 250, 1080, 150, lt, alpha=160)
        particles(img, lt, 105, 100, color=(190, 250, 240))
        traveller(img, 330, 1660, 500, lt, staff_side=1)
    elif shot == 6:
        # light ribbons spiralling into the portal
        d = ImageDraw.Draw(img, "RGBA")
        for k in range(5):
            pts = []
            for i in range(41):
                u = i / 40
                a = lt * 1.8 + k * math.tau / 5 + u * 4.6
                rr = 430 * (1 - u * 0.82)
                pts.append((540 + rr * math.cos(a), 800 + rr * 1.12 * math.sin(a)))
            d.line(pts, fill=lerp(PINK, (160, 240, 255), k / 5) + (210,), width=7)
        sigil(img, 540, 800, 330, lt, alpha=200)
        particles(img, lt, 106, 130)
        traveller(img, 540, 1640, 540, lt, cast=min(lt / 2.5, 1.0))
    elif shot == 7:
        island(img, 330, 1080, 1.25, lt, 7)
        island(img, 800, 760, 0.85, lt, 8)
        island(img, 720, 1420, 1.0, lt, 9)
        island(img, 190, 560, 0.6, lt, 10)
        # light bridge between islands
        d = ImageDraw.Draw(img, "RGBA")
        pts = [(430 + i * 8, 1010 - math.sin(i / 34 * math.pi) * 90 + i * 9)
               for i in range(35)]
        d.line(pts, fill=(255, 240, 210, 220), width=6)
        particles(img, lt, 107, 80, color=(255, 240, 220))
        traveller(img, 330, 1052, 430, lt)
    else:
        sigil(img, 540, 560, 400, lt, alpha=150)
        # sigil burst rays
        d = ImageDraw.Draw(img, "RGBA")
        burst = 0.55 + 0.45 * math.sin(min(lt / 3, 1) * math.pi / 2)
        for i in range(16):
            a = i * math.tau / 16 + lt * 0.12
            r0, r1 = 330, 330 + 300 * burst
            d.line([540 + r0 * math.cos(a), 560 + r0 * math.sin(a),
                    540 + r1 * math.cos(a), 560 + r1 * math.sin(a)],
                   fill=(255, 225, 170, 150), width=5)
        particles(img, lt, 108, 120)
        traveller(img, 500, 1552, 520, lt, cast=0.7)
        chrome_text(img, "ASTRAL AGE", 540, 1668, 104, tracking=16)
    # push-in crop
    if zoom > 1.001:
        cw, ch = int(W / zoom), int(H / zoom)
        x0, y0 = (W - cw) // 2, (H - ch) // 2
        img = img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
    # vignette + light grain
    arr = np.array(img.convert("RGB")).astype(float)
    arr *= VIG[..., None]
    grain = rng.normal(0, 3.2, (H, W, 1))
    arr = np.clip(arr + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def make_audio(path):
    """Original New Age score: slow pad chords + bell arpeggio + swell."""
    sr = 44100
    n = sr * DUR
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    chords = [  # A minor add9, F maj7, C maj7, G add9 (Hz roots + chord tones)
        [110.0, 164.81, 261.63, 329.63, 493.88],
        [87.31, 130.81, 220.0, 329.63, 440.0],
        [130.81, 196.0, 261.63, 392.0, 493.88],
        [98.0, 146.83, 246.94, 392.0, 587.33],
    ]
    seg = DUR / 8
    for i in range(8):
        chord = chords[i % 4]
        start = int(i * seg * sr)
        length = int(seg * sr)
        tt = np.arange(length) / sr
        env = np.minimum(tt / 2.2, 1) * np.minimum((seg - tt) / 2.2, 1)
        env = np.clip(env, 0, 1) ** 1.5
        for j, f in enumerate(chord):
            for harm, amp in [(1, 0.16), (2, 0.05), (3, 0.018)]:
                ph = j * 0.7 + harm
                wave_ = np.sin(2 * np.pi * f * harm * tt + ph)
                wave_ *= 1 + 0.25 * np.sin(2 * np.pi * 0.07 * tt + ph)
                pan = 0.5 + 0.32 * math.sin(j * 1.9)
                out[start:start + length, 0] += wave_ * amp * env * (1 - pan * 0.5)
                out[start:start + length, 1] += wave_ * amp * env * (0.5 + pan * 0.5)
        # bell arpeggio, pentatonic over the chord
        scale = [chord[2] * 2, chord[3] * 2, chord[4] * 2, chord[3] * 4,
                 chord[4] * 2, chord[2] * 4]
        for k in range(16):
            f = scale[(k * 2 + i) % len(scale)]
            s0 = start + int(k * seg / 16 * sr)
            ln = int(1.6 * sr)
            tt2 = np.arange(ln) / sr
            bell = (np.sin(2 * np.pi * f * tt2) + 0.4 * np.sin(2 * np.pi * f * 2.76 * tt2)
                    + 0.15 * np.sin(2 * np.pi * f * 5.4 * tt2))
            bell *= np.exp(-tt2 * 2.6) * 0.11
            pan = 0.5 + 0.4 * math.sin(k * 1.3 + i)
            end = min(s0 + ln, n)
            out[s0:end, 0] += bell[:end - s0] * (1 - pan * 0.6)
            out[s0:end, 1] += bell[:end - s0] * (0.4 + pan * 0.6)
    # soft cosmic swell noise, lowpassed by cumulative smoothing
    noise = rng.normal(0, 1, n)
    kernel = np.exp(-np.arange(4000) / 900)
    swell = np.convolve(noise, kernel / kernel.sum() * 60, mode="same")
    swell *= 0.05 * (0.6 + 0.4 * np.sin(2 * np.pi * t / 16))
    out[:, 0] += swell
    out[:, 1] += np.roll(swell, 3000)
    fade = np.minimum(t / 2.5, 1) * np.minimum((DUR - t) / 3.5, 1)
    out *= np.clip(fade, 0, 1)[:, None]
    out = np.clip(out / max(np.abs(out).max(), 1e-6) * 0.82, -1, 1)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((out * 32767).astype(np.int16).tobytes())


def main():
    audio = os.path.join(HERE, "_score.wav")
    make_audio(audio)
    video = os.path.join(HERE, "video.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", audio,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "27",
           "-preset", "medium", "-c:a", "aac", "-b:a", "160k",
           "-t", str(DUR), "-movflags", "+faststart", video]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = FPS * DUR
    prev = None
    for f in range(total):
        t = f / FPS
        shot = min(int(t // SHOT) + 1, 8)
        lt = t - (shot - 1) * SHOT
        img = frame(shot, lt)
        # 0.5s crossfade into each new shot
        if lt < 0.5 and shot > 1 and prev is not None:
            img = Image.blend(prev, img, lt / 0.5)
        prev = img
        proc.stdin.write(img.tobytes())
        if f % 192 == 0:
            print(f"frame {f}/{total}", flush=True)
    proc.stdin.close()
    proc.wait()
    os.remove(audio)
    print("wrote", video)


if __name__ == "__main__":
    main()
