#!/usr/bin/env python3
"""Draws the README art: a New Year's Eve riverbank, half anime, half coloured ASCII.

    python scripts/new_year.py            # writes assets/new-year.svg

Once assets/stats.json holds weekly contributions (see github_data.py) the skyline is the
real graph: one building per week, taller = busier, lit windows = days with commits.
Until then the city is just a city.

No JavaScript (GitHub strips it): every firework is simulated here, snapped to a
character grid and baked into CSS-toggled frames.
"""
import math, random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import github_data

OUT = Path(__file__).resolve().parent.parent / "assets"
CW, CH, COLS, ROWS = 6, 10, 200, 68          # character cell and grid
W, H = COLS * CW, ROWS * CH
WATER, BANK = 400, 560                       # y of the waterline / the near bank
LOOP, DT = 18.0, 0.085                       # seconds per loop / per frame
# In December this is already next year; the rest of the year it is the current one.
YEAR = str((datetime.now(timezone.utc) + timedelta(days=31)).year)
rnd = random.Random(2027)

COL = {}                                     # colour -> css class


def cls(c):
    return COL.setdefault(c, f"c{len(COL)}")


def text(cells):
    """[(col, row, char, colour)] -> compact <text> runs with every glyph pinned to the grid."""
    runs = defaultdict(list)
    for x, y, ch, c in cells:
        if 0 <= x < COLS and 0 <= y < ROWS and ch != " ":
            runs[y, c].append((x, ch))
    out = []
    for (y, c), v in sorted(runs.items()):
        v.sort()
        xs = " ".join(str(x * CW) for x, _ in v)
        out.append(f'<text class="{cls(c)}" y="{y*CH+8}" x="{xs}">{escape("".join(ch for _, ch in v))}</text>')
    return "".join(out)


def mix(a, b, t):
    pa, pb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(pa, pb))


# ---------------------------------------------------------------- city + water
def city(weeks):
    base, rects, cells, lit = WATER // CH, [], [], []
    if weeks:
        top = max(max(map(sum, weeks)), 1)
        blds = [(12 + i * 3, 3, 1 + round(8 * math.sqrt(sum(w) / top)), w) for i, w in enumerate(weeks)]
    else:
        blds, x = [], 2
        while x < 184:
            w = rnd.choice([3, 4, 5, 6, 8])
            blds.append((x, w, rnd.choice([2, 3, 4, 4, 5, 6, 7, 9]), None))
            x += w + rnd.choice([0, 0, 0, 1])
    for bx, bw, bh, week in blds:
        shade = rnd.choice(["#141a3a", "#181c42", "#10183a", "#1b1a40"])
        rects.append(f'<rect x="{bx*CW}" y="{(base-bh)*CH}" width="{bw*CW}" height="{bh*CH}" fill="{shade}"/>')
        if bh > 6:
            cells.append((bx + bw // 2, base - bh - 1, "|", "#5a6296"))
            lit.append((bx + bw // 2, base - bh - 2, "*", "#ff5a6e"))
        chance = sum(c > 0 for c in week) / 7 if week else .5
        for r in range(base - bh, base):
            for c in range(bx, bx + bw):
                if r > base - bh and (c - bx) % 2 == (bw % 2 == 0) and rnd.random() < chance:
                    cell = (c, r, rnd.choice("::=o"), rnd.choice(["#ffd27a", "#ffb454", "#ffe9b0", "#9fd8ff"]))
                    (lit if rnd.random() < .15 else cells).append(cell)
                else:
                    cells.append((c, r, "_" if r == base - bh else rnd.choice("|#H"), "#2c3466"))
    # far shoreline and the streaks each building drops into the river
    cells += [(x, base, rnd.choice("_=-_"), "#4b4a78") for x in range(COLS)]
    streaks = []
    for bx, bw, bh, _ in blds:
        for c in range(bx, bx + bw):
            if rnd.random() < .5:
                col = rnd.choice(["#ffb454", "#ffd27a", "#d98a5a", "#7fb4e8"])
                for d in range(1, bh + 3):
                    if rnd.random() < 1 - d / (bh + 4):
                        streaks.append((c, base + d, rnd.choice("~-:="), mix(col, "#0d1738", round(min(.85, .25 + d * .07), 1))))
    return "".join(rects), cells, lit, streaks


def water():
    layers = [[], [], []]
    for y in range(WATER // CH + 1, BANK // CH + 2):
        near = (y * CH - WATER) / (BANK - WATER)
        x = 0
        while x < COLS:
            n = rnd.randint(1, 3 + int(5 * near))
            if rnd.random() < .42:
                col = rnd.choice(["#2f3478", "#4a3f88", "#262a60", "#6a4a88"])
                for i in range(n):
                    layers[y % 3].append((x + i, y, rnd.choice("~~~-"), col))
            x += n + rnd.randint(1, 5)
    return layers


# ---------------------------------------------------------------- the near bank
class Parts:
    """Cel-shaded shapes, emitted as SVG and also rasterised so ASCII texture can follow them.

    Coordinates are local: `at()` puts the origin on the grass, y up is negative.
    """
    S, INK = 2, "#1b1033"

    def __init__(self):
        self.svg, self.cols = [], []
        self.im = Image.new("I", (W * self.S, H * self.S), 0)
        self.d = ImageDraw.Draw(self.im)
        self.at(0)

    def at(self, x, s=1.0, dy=16):
        self.o = (x, ground(x) + dy, s)

    def pt(self, x, y):
        ox, oy, s = self.o
        return round(ox + x * s, 1), round(oy + y * s, 1)

    def _id(self, c, tex):
        self.cols.append(c if tex else None)
        return len(self.cols), mix(c, "#1a1038", .45 if tex else .28)

    def ell(self, x, y, rx, ry, c, tex=True, ink=1.6):
        (i, f), (x, y), s = self._id(c, tex), self.pt(x, y), self.o[2]
        rx, ry = rx * s, ry * s
        line = f' stroke="{self.INK}" stroke-width="{ink}"' if ink else ""
        self.svg.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{f}"{line}/>')
        self.d.ellipse([v * self.S for v in (x - rx, y - ry, x + rx, y + ry)], fill=i)

    def poly(self, pts, c, tex=True, ink=1.6):
        (i, f), pts = self._id(c, tex), [self.pt(*q) for q in pts]
        self.svg.append(f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}Z" fill="{f}" stroke="{self.INK if ink else f}" stroke-width="{ink or 1}" stroke-linejoin="round"/>')
        self.d.polygon([(x * self.S, y * self.S) for x, y in pts], fill=i)

    def limb(self, pts, w, c, tex=True, ink=1.6):
        (i, f), pts, w = self._id(c, tex), [self.pt(*q) for q in pts], w * self.o[2]
        path = f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}" fill="none" stroke-linecap="round" stroke-linejoin="round"'
        if ink:
            self.svg.append(f'{path} stroke="{self.INK}" stroke-width="{w + 2 * ink:.1f}"/>')
        self.svg.append(f'{path} stroke="{f}" stroke-width="{w:.1f}"/>')
        self.d.line([(x * self.S, y * self.S) for x, y in pts], fill=i, width=round(w * self.S), joint="curve")
        for x, y in pts:
            self.d.ellipse([(x - w / 2) * self.S, (y - w / 2) * self.S, (x + w / 2) * self.S, (y + w / 2) * self.S], fill=i)

    def raw(self, x, y, markup):
        x, y = self.pt(x, y)
        self.svg.append(f'<g transform="translate({x} {y}) scale({self.o[2]})">{markup}</g>')

    def cells(self):
        px, out = self.im.load(), []
        at = lambda x, y: px[int((x * CW + 3) * self.S), int((y * CH + 5) * self.S)] if 0 <= y < ROWS else 0
        for y in range(ROWS):
            for x in range(COLS):
                if (i := at(x, y)) and (c := self.cols[i - 1]):
                    rim = not at(x, y - 1)              # top edges catch the firework light
                    out.append((x, y, rnd.choice("*+%&" if rim else "#%*+=:"), mix(c, "#fff1f8", .6 if rim else .05)))
        return out


SKIN = "#ffd9c2"


def ground(x):
    return BANK + 9 * math.sin(x / 130) + 5 * math.sin(x / 47 + 1)


def mirrored(pts):
    return [(-x, y) for x, y in pts]


def legs(p, trousers, boots):
    for m in (-1, 1):
        p.limb([(m * 8, -26), (m * 9, -8)], 11, trousers)
        p.limb([(m * 9, -9), (m * 10, -2)], 12, boots, tex=False)


def torso(p, c, skin=SKIN):
    p.poly([(-13, -66), (13, -66), (23, -56), (16, -22), (-16, -22), (-23, -56)], c)
    p.limb([(0, -66), (0, -74)], 10, skin, tex=False)


def spikes(p, hair, lo=20, hi=26):
    """Hair from behind: a jagged crown and a jagged nape."""
    pts = []
    for k in range(15):
        a, rad = math.radians(165 + k * 15), hi if k % 2 else lo
        pts.append((math.cos(a) * rad, -91 + math.sin(a) * rad))
    p.poly(pts + [(17, -76), (11, -80), (6, -72), (0, -78), (-6, -72), (-11, -80), (-17, -76)], hair, tex=False)


def doom(p):
    p.limb([(16, -58), (33, -68), (39, -84)], 11, "#3fae62")
    p.limb([(35, -74), (40, -92)], 10, "#c3cad6", tex=False)                    # raised gauntlet
    p.ell(41, -97, 7, 7, "#d5dbe6", tex=False)
    p.raw(41, -112, '<g class="s2"><circle r="17" fill="#7dff9a" opacity=".22"/><circle r="9" fill="#a8ffb8" opacity=".6"/><circle r="4" fill="#fff"/></g>')
    p.poly([(-15, -70), (15, -70), (25, -52), (31, -22), (37, 0), (27, -4), (19, 1), (9, -4), (0, 1), (-9, -4), (-19, 1), (-27, -4), (-37, 0), (-31, -22), (-25, -52)], "#2f9e57")
    p.raw(0, 0, '<path d="M-9 -60Q-14 -30 -18 -6M9 -60Q14 -30 18 -6M0 -58V-6" fill="none" stroke="#0a2a1a" stroke-width="2" opacity=".6"/>')
    p.poly([(2, -124), (-13, -113), (-23, -95), (-25, -76), (-17, -64), (0, -58), (17, -64), (25, -76), (23, -95), (14, -112)], "#3cc46c", tex=False)
    p.raw(0, 0, '<path d="M2 -120Q-4 -92 0 -62M-15 -104Q-19 -86 -14 -68M16 -104Q19 -86 14 -68" fill="none" stroke="#0a2a1a" stroke-width="2" opacity=".55"/>')
    for m in (-1, 1):
        p.ell(m * 21, -63, 5, 5, "#ffd75e", tex=False)                          # cloak clasps


def thor(p):
    legs(p, "#3f4a70", "#c9a24a")
    p.limb([(15, -60), (40, -68), (52, -88)], 11, "#9aa6bd")
    p.limb([(53, -84), (53, -116)], 5, "#8a5a38", tex=False)                    # Mjolnir
    p.poly([(34, -138), (72, -138), (72, -116), (34, -116)], "#c8d0de", tex=False)
    p.raw(53, -127, '<path d="M-13 -11V11M13 -11V11" stroke="#6a7488" stroke-width="2"/>')
    p.ell(53, -92, 6, 6, SKIN, tex=False)
    p.raw(53, -138, '<g class="zap" fill="none" stroke-linejoin="bevel"><path d="M0 0L12 -34L-6 -52L14 -104L-10 -126L16 -190L-4 -214L18 -300" stroke="#8fd0ff" stroke-width="9" opacity=".35"/><path d="M0 0L12 -34L-6 -52L14 -104L-10 -126L16 -190L-4 -214L18 -300M14 -104L38 -138L30 -156M-10 -126L-34 -164" stroke="#f2fbff" stroke-width="2.6"/></g>')
    p.limb([(-15, -60), (-27, -44), (-26, -28)], 11, "#9aa6bd")
    p.poly([(-16, -68), (16, -68), (24, -44), (33, -4), (20, -9), (10, -2), (0, -9), (-10, -2), (-20, -9), (-33, -4), (-24, -44)], "#e0303f")
    p.poly([(-19, -98), (19, -98), (23, -74), (20, -52), (13, -60), (8, -48), (1, -58), (-6, -47), (-12, -59), (-20, -51), (-23, -74)], "#ffd76a", tex=False)
    p.poly([(-21, -90), (-20, -103), (-12, -113), (0, -117), (12, -113), (20, -103), (21, -90), (0, -86)], "#c8d0de", tex=False)
    wing = [(18, -92), (22, -108), (42, -130), (39, -117), (46, -115), (37, -106), (41, -101), (28, -94)]
    p.poly(wing, "#ffffff", tex=False)
    p.poly(mirrored(wing), "#ffffff", tex=False)


def iron_man(p):
    red, gold = "#e02a35", "#ffc845"
    for m in (-1, 1):                                                            # boot jets, then armour
        p.raw(m * 10, 2, '<g class="s2"><path d="M-5 0Q0 34 5 0Z" fill="#6fdcff" opacity=".75"/><path d="M-2.5 0Q0 18 2.5 0Z" fill="#fff"/></g>')
        p.limb([(m * 8, -26), (m * 9, -16)], 11, gold, tex=False)
        p.limb([(m * 9, -13), (m * 10, -2)], 12, red, tex=False)
        p.limb([(m * 19, -58), (m * 31, -46)], 10, gold, tex=False)
        p.limb([(m * 32, -43), (m * 40, -28)], 11, red, tex=False)
        p.raw(m * 43, -21, '<g class="s2"><circle r="11" fill="#6fdcff" opacity=".35"/><circle r="4.5" fill="#eaffff"/></g>')
    torso(p, red, red)
    p.poly([(-16, -36), (-9, -30), (-9, -22), (-16, -22)], gold, tex=False)
    p.poly([(16, -36), (9, -30), (9, -22), (16, -22)], gold, tex=False)
    p.raw(0, -48, '<path d="M0 -14V22M-13 -8L-5 4M13 -8L5 4" stroke="#4a0a18" stroke-width="2" fill="none"/>')
    for m in (-1, 1):
        p.ell(m * 20, -59, 8, 7, red, tex=False)
    p.poly([(-19, -80), (-20, -98), (-13, -110), (0, -114), (13, -110), (20, -98), (19, -80), (11, -71), (-11, -71)], red, tex=False)
    p.raw(0, -92, '<path d="M0 -20V4M-14 4H14M-9 4L-7 19M9 4L7 19" stroke="#4a0a18" stroke-width="2" fill="none"/>')
    for m in (-1, 1):
        p.ell(m * 20, -89, 3.5, 7, gold, tex=False)


def captain(p):
    blue = "#3f72dc"
    legs(p, blue, "#a03a34")
    for m in (-1, 1):
        p.limb([(m * 19, -58), (m * 30, -42)], 10, blue)
        p.limb([(m * 31, -40), (m * 27, -24)], 11, "#c23a3a", tex=False)
    torso(p, blue)
    for rad, c in ((25, "#e8303c"), (19.5, "#f4f4fa"), (14, "#e8303c"), (9, "#3568d8")):   # the shield, slung on his back
        p.ell(0, -43, rad, rad, c, tex=False, ink=1.6 if rad == 25 else 0)
    star = " ".join(f"{math.sin(k*math.pi/5)*(8.6 if k % 2 == 0 else 3.4):.1f},{-math.cos(k*math.pi/5)*(8.6 if k % 2 == 0 else 3.4):.1f}" for k in range(10))
    p.raw(0, -43, f'<polygon points="{star}" fill="#d8d8ea"/><path d="M-17 -12A21 21 0 0 1 -4 -20" fill="none" stroke="#fff" stroke-width="2.5" opacity=".55" stroke-linecap="round"/>')
    p.poly([(-19, -80), (-20, -96), (-13, -109), (0, -113), (13, -109), (20, -96), (19, -80), (10, -72), (-10, -72)], blue, tex=False)
    for m in (-1, 1):
        p.poly([(m * 16, -92), (m * 27, -106), (m * 25, -98), (m * 29, -96), (m * 20, -87)], "#ffffff", tex=False)


def reed(p):
    """Returns where the far end of that arm got to."""
    blue, black = "#4aa0f0", "#3a3a52"
    legs(p, blue, black)
    arm = [(16 + 104 * t, -57 - 72 * t * t + 17 * math.sin(t * math.tau * 1.25)) for t in (k / 14 for k in range(15))]
    p.limb(arm, 9, blue, tex=False)
    p.limb(arm[-2:], 11, black, tex=False)
    hx, hy = arm[-1]
    p.ell(hx + 3, hy - 3, 6, 6, black, tex=False)
    p.limb([(hx + 4, hy - 6), (hx + 9, hy - 28)], 2, "#e8e8f8", tex=False, ink=0)
    p.limb([(-19, -58), (-29, -42), (-22, -28)], 10, blue)
    torso(p, blue)
    p.limb([(-11, -66), (11, -66)], 6, black, tex=False)
    p.limb([(-15, -25), (15, -25)], 5, black, tex=False)
    for m in (-1, 1):
        p.ell(m * 19, -86, 4, 6, SKIN, tex=False)
    p.poly([(-18, -78), (-20, -96), (-15, -109), (-4, -115), (8, -114), (17, -107), (20, -94), (18, -78), (9, -73), (-9, -73)], "#9a6440", tex=False)
    for m in (-1, 1):                                                            # the white temples
        p.poly([(m * 20, -98), (m * 13, -97), (m * 12, -77), (m * 18, -78)], "#ffffff", tex=False, ink=0)
    return p.pt(hx + 10, hy - 32)


def zoro(p):
    green = "#3f8a5c"
    legs(p, "#3a4a48", "#3a3440")
    p.limb([(-19, -58), (-32, -68), (-35, -88)], 10, green)                      # cheers
    p.limb([(-28, -65), (-34, -72)], 11, "#26222e", tex=False)                    # bandana
    p.poly([(-42, -97), (-28, -97), (-28, -114), (-32, -119), (-32, -127), (-38, -127), (-38, -119), (-42, -114)], "#f0ead8", tex=False)
    p.raw(-35, -105, '<text text-anchor="middle" y="4" style="font:bold 11px serif" fill="#8a2a34">\u9152</text>')
    p.ell(-35, -92, 6, 6, SKIN, tex=False)
    p.limb([(19, -58), (28, -46), (21, -38)], 10, green)
    p.poly([(-13, -66), (13, -66), (23, -56), (19, -32), (27, -7), (14, -11), (5, -6), (-5, -11), (-14, -6), (-27, -9), (-19, -32), (-23, -56)], green)
    p.limb([(0, -66), (0, -74)], 10, SKIN, tex=False)
    p.poly([(-20, -40), (20, -40), (21, -30), (-21, -30)], "#e0384a", tex=False)
    for k, c in enumerate(("#f8f8ff", "#e0384a", "#7a5ab0")):                     # three swords
        dy = k * 9
        p.limb([(14, -46 + dy), (62, -30 + dy * 1.35)], 5, c, tex=False)
        p.limb([(4, -49 + dy), (12, -46.5 + dy)], 5, mix(c, "#1a1030", .45), tex=False)
        p.ell(14, -46 + dy, 2.5, 5, "#ffd75e", tex=False)
    for m in (-1, 1):
        p.ell(m * 19, -86, 4, 6, SKIN, tex=False)
    spikes(p, "#6fd87a", 19, 23)
    for k in range(3):
        p.ell(-22 + k * 2.5, -77 + k, 1.3, 4, "#ffd75e", tex=False, ink=.6)


def shiba(p):
    p.poly([(-20, 0), (-19, -24), (-10, -40), (10, -40), (19, -24), (20, 0)], "#f0a050")
    for m in (-1, 1):
        p.poly([(m * 5, -66), (m * 18, -80), (m * 21, -56)], "#f0a050", tex=False)
    p.ell(0, -52, 22, 18, "#f0a050", tex=False)
    p.limb([(-13, -33), (13, -33)], 5, "#e0405a", tex=False)


def people():
    p = Parts()
    p.at(74, 1.35); doom(p)
    p.at(196, 1.3); thor(p)
    p.at(515, 1.3, dy=-14); iron_man(p); jets = p.pt(0, 8)
    p.at(640, 1.35); captain(p)
    p.at(768, 1.35); spark = reed(p)
    p.at(868, 1.0); shiba(p); tail = p.pt(0, -14)
    p.at(1022, 1.35); zoro(p)
    return p, jets, tail, spark


def scenery():
    """Mt Fuji, big summer-film clouds and a torii standing in the river."""
    fuji = ('<path d="M470 400Q640 350 718 268Q730 262 742 266Q756 261 768 268Q850 352 1020 400Z" fill="url(#fuji)"/>'
            '<path d="M718 268Q730 262 742 266Q756 261 768 268L800 302L786 298L778 314L764 298L750 318L738 299L722 314L712 298L690 300Z" fill="#a898c8" opacity=".75"/>')
    blobs, cells = [], []
    for cx, cy, k in ((60, 350, 1.25), (330, 378, .8), (1010, 340, 1.15), (640, 392, .6)):
        for dx, dy, q in ((-95, 26, 30), (-58, 8, 42), (-15, -20, 54), (34, -4, 46), (74, 14, 36), (112, 30, 24)):
            blobs.append((cx + dx * k, cy + dy * k, q * k))
    clouds = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{q:.0f}"/>' for x, y, q in blobs)
    clouds = f'<g fill="url(#cloud)">{clouds}</g>'
    for y in range(24, 40):
        for x in range(COLS):
            px, py = x * CW + 3, y * CH + 5
            v = max(1 - math.hypot(px - a, py - b) / q for a, b, q in blobs)
            if v > 0 and rnd.random() < .5:
                cells.append((x, y, rnd.choice("oO0()~" if v < .35 else ".:~"), mix("#80609c", "#45306a", min(1, max(0, (py - 270) / 130)))))
    torii = """<g id="torii" stroke="#3a1030" stroke-width="1.5"><path d="M326 492L334 404H345L341 492ZM419 492L415 404H426L434 492Z" fill="#8a2440"/><path d="M322 422H438V432H322Z" fill="#9c2c48"/><path d="M306 388Q380 402 454 388L450 404Q380 414 310 404Z" fill="#a83450"/><path d="M302 380Q380 396 458 380L455 389Q380 403 305 389Z" fill="#3a2050"/><path d="M372 407H388V424H372Z" fill="#ffd27a"/></g>"""
    return fuji, clouds, cells, torii


def train():
    car = "[o o o o o]"
    s = "=".join([car] * 4) + ">"
    cells = [(i, 0, ch, "#fff0a8" if ch == "o" else "#9fb4ff") for i, ch in enumerate(s)]
    return f'<g class="train"><rect x="0" y="0" width="{len(s)*CW}" height="10" fill="#2a2f6a"/>{text(cells)}<rect y="17" width="{len(s)*CW}" height="3" fill="#ffe9a0" opacity=".35"/></g>'


def petals(n, w, h, k="pt"):
    out = ""
    for i in range(n):
        x, y = rnd.uniform(.05, 1.25) * w, rnd.uniform(-.1, .55) * h
        d = rnd.uniform(9, 17)
        out += (f'<g transform="translate({x:.0f} {y:.0f}) scale({rnd.uniform(.7, 1.4):.2f})"><path class="{k}" style="animation-duration:{d:.1f}s;animation-delay:-{rnd.uniform(0, d):.1f}s" '
                f'd="M0 0Q6 -6 11 -1L9 1L11 4Q5 7 0 0Z" fill="{rnd.choice(["#ffb7d9", "#ff9ccb", "#ffd9ec"])}"/></g>')
    return out


def bank():
    pts = [(x, round(ground(x), 1)) for x in range(0, W + 1, 20)]
    svg = f'<path d="M0 {H}L{"L".join(f"{x} {y}" for x, y in pts)}L{W} {H}Z" fill="#060d16"/>'
    cells = []
    for x in range(COLS):
        top = int(ground(x * CW) // CH)
        for y in range(top, ROWS):
            d = y - top
            if d == 0:
                cells.append((x, y, rnd.choice("\\|/,;|'"), rnd.choice(["#3a7a68", "#539a7c", "#2a5c54"])))
            elif rnd.random() < .8 - d * .05:
                cells.append((x, y, rnd.choice("|/\\;:,.\"'"), rnd.choice(["#1b4040", "#173636", "#234c48"] if d < 4 else ["#12292f", "#0f2229"])))
            if d > 1 and rnd.random() < .012:
                cells.pop(); cells.append((x, y, "*", rnd.choice(["#e88aa8", "#f0d070", "#a0b8f0"])))
    return svg, cells


def tree():
    svg, cells, lights = [], [], []
    trunk = [(1136, 575), (1144, 470), (1128, 380), (1150, 380), (1160, 470), (1172, 575)]
    svg.append(f'<path d="M{"L".join(f"{x} {y}" for x, y in trunk)}Z" fill="#1c1418"/>')
    for y in range(38, 58):
        for x in range(COLS):
            cx = 1150 - (8 if y < 44 else 0)
            if abs(x * CW - cx) < 9 + max(0, y - 52) * 2:
                cells.append((x, y, rnd.choice("|}{|H"), rnd.choice(["#5a4238", "#6e5142", "#453229"])))
    blobs = [(1140, 300, 62, 50), (1090, 345, 48, 36), (1185, 340, 50, 48), (1165, 245, 48, 40), (1120, 385, 40, 24)]
    svg += [f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="#3a1a40"/>' for x, y, a, b in blobs]
    for y in range(ROWS):
        for x in range(COLS):
            v = max(1 - ((x * CW + 3 - a) / c) ** 2 - ((y * CH + 5 - b) / d) ** 2 for a, b, c, d in blobs)
            if v > 0 and rnd.random() < .55 + v:
                if rnd.random() < .05:
                    lights.append((x, y, "o", rnd.choice(["#ffd76a", "#ff7a7a", "#7ae0ff", "#b58aff"])))
                else:
                    cells.append((x, y, rnd.choice("&%@*8o"), rnd.choice(["#b8608f", "#d080a8", "#94467a", "#e0a0c0"])))
    return "".join(svg), cells, lights


# ---------------------------------------------------------------- fireworks
HUES = {"red": "#ff4d5e", "gold": "#ffc14d", "cyan": "#4de1ff", "violet": "#cfa6ff",
        "green": "#6dff9e", "pink": "#ff7ad1", "blue": "#6d9bff"}


def frame(cells, t, dur=1):
    """A group visible for `dur` frames starting at t seconds into every loop."""
    n = "f" if dur == 1 else "h"
    return f'<g class="{n}" style="animation-delay:{t:.2f}s">{text(cells)}</g>' if cells else ""


def dedupe(cells):
    seen = {}
    for c in cells:                                      # first (brightest) wins
        seen.setdefault(c[:2], c)
    return list(seen.values())


def burst(t0, x, y, kind, hue, hue2=None, size=1.0):
    out, c1, c2 = [], HUES[hue], HUES[hue2 or hue]
    rise = 9
    for i in range(rise):                                # the rocket
        k = 1 - (1 - (i + 1) / rise) ** 2
        ry = WATER - 10 - (WATER - 10 - y) * k
        rx = x + 14 * (1 - k)
        out.append(frame(dedupe([(int(rx // CW), int((ry + d * 10) // CH), ch, col) for d, ch, col in
                   ((0, "^", "#fff6d8"), (1, "|", "#ffc14d"), (2, ":", "#a8743a"), (3, ".", "#5c4334"))]), t0 + i * DT))
    n = {"peony": 80, "ring": 44, "willow": 60, "palm": 13}[kind]
    ps = []
    for i in range(n):
        a = i * 2.39996 if kind in ("peony", "willow") else i * math.tau / n
        r = {"peony": math.sqrt((i + .5) / n), "willow": .35 + .65 * rnd.random()}.get(kind, 1)
        if kind == "ring" and i % 4 == 0:
            r = .45
        v = 330 * size * r * rnd.uniform(.95, 1.05)
        ps.append((math.cos(a) * v, math.sin(a) * v, c2 if (r < .55 or (kind == "palm" and i % 2)) else c1))
    life = {"willow": 25, "palm": 22}.get(kind, 19)
    trail = {"willow": 6, "palm": 6, "peony": 2, "ring": 1}[kind]
    grav = 95 if kind in ("willow", "palm") else 45

    def pos(vx, vy, t):
        k = 2.9
        e = (1 - math.exp(-k * t)) / k
        return x + vx * e, y + vy * e + grav * t * t / 2
    for f in range(life):
        age, cells = f / life, []
        for j in range(trail + 1):                       # heads first, then trails
            if f - j < 0:
                break
            for q, (vx, vy, c) in enumerate(ps):
                if age > .6 and (q * 7 + f * 3) % 10 < (age - .6) * 22:
                    continue                             # flicker out
                px, py = pos(vx, vy, (f - j + .6) * DT)
                heat = age + j * .13
                ch = "@O*+:.'"[min(6, int(heat * 6))]
                col = mix("#ffffff", c, min(1, round(heat * 4) / 4 + .25)) if heat < .45 else mix(c, "#141433", min(.75, round((heat - .45) * 4) / 4))
                if py < WATER:
                    cells.append((int(px // CW), int(py // CH), ch, col))
        out.append(frame(dedupe(cells), t0 + (rise + f) * DT))
    return "".join(out), (t0 + rise * DT, x, y, c1)


def glyph_cells(s, px_h, cx, top, squeeze=1.0):
    """Rasterise text into grid cells (PIL's bundled font, so CI matches local)."""
    f = ImageFont.load_default(200)
    x0, y0, x1, y1 = f.getbbox(s, stroke_width=7)
    im = Image.new("L", (int(x1 - x0), int(y1 - y0)))
    ImageDraw.Draw(im).text((-x0, -y0), s, 255, font=f, stroke_width=7, stroke_fill=255)
    rows = round(px_h / CH)
    cols = round(im.width / im.height * px_h * squeeze / CW)
    im = im.resize((cols, rows), Image.LANCZOS)
    ox = round(cx / CW - cols / 2)
    return [(ox + x, top + y) for y in range(rows) for x in range(cols) if im.getpixel((x, y)) > 125]


def finale(t0):
    """Four shells burst and every spark flies to its place in the year."""
    pts, out, glows = [], [], []
    pal = ["gold", "pink", "cyan", "violet"]
    for i, d in enumerate(YEAR):
        cx = 300 + i * 190
        glows.append((t0, cx, 175, HUES[pal[i]]))
        for gx, gy in glyph_cells(d, 170, cx, 9, 1.1):
            pts.append((cx, 175, gx, gy, HUES[pal[i]], rnd.random()))
    for f in range(10):                                  # fly in
        k = 1 - (1 - (f + 1) / 11) ** 3
        cells = []
        for cx, cy, gx, gy, c, r in pts:
            kk = min(1, k * (.8 + .3 * r))
            x, y = cx / CW + (gx - cx / CW) * kk, cy / CH + (gy - cy / CH) * kk
            cells.append((int(x), int(y), "@O*+"[min(3, f // 3)], mix("#ffffff", c, round(k, 1))))
        out.append(frame(dedupe(cells), t0 + f * DT))
    hold0, hold = t0 + 10 * DT, 5.0
    a, b = [], []
    for _, _, gx, gy, c, r in pts:                       # hold, twinkling between two exposures
        hot = mix(c, "#ffffff", .6)
        a.append((gx, gy, "@" if r < .3 else "#", hot if r < .3 else c))
        b.append((gx, gy, "@" if r > .7 else "#", hot if r > .7 else c))
    greet = [(x, y, "#", "#fff3cf") for x, y in glyph_cells("HAPPY NEW YEAR", 52, 585, 2, 1.05)]
    out.append(f'<g class="h k" style="animation-delay:{hold0:.2f}s">{text(greet)}<g class="ta">{text(a)}</g><g class="tb">{text(b)}</g></g>')
    for f in range(16):                                  # let go
        t, cells = (f + 1) * DT, []
        for cx, cy, gx, gy, c, r in pts:
            if r < f / 16:
                continue
            x = gx * CW + (r - .5) * 60 * t
            y = gy * CH + 130 * t * t * (.5 + r)
            if y < WATER:
                cells.append((int(x // CW), int(y // CH), "#*+:."[min(4, f // 3)], mix(c, "#141433", round(f / 22, 1))))
        out.append(frame(dedupe(cells), hold0 + hold + f * DT))
    return "".join(out), glows


def hero():
    weeks = github_data.load().get("weeks")
    stars = [[], [], []]
    for _ in range(230):
        x, y = rnd.randrange(COLS), int(rnd.random() ** 1.3 * 34)
        stars[rnd.randrange(3)].append((x, y, rnd.choice("....''+*"), rnd.choice(["#7f8ac4", "#c9d2ff", "#5a659e", "#ffe6b8"])))
    rects, bld, blink, streaks = city(weeks)
    waves = water()
    p, jets, tail, spark = people()
    bank_svg, grass = bank()
    tree_svg, leaves, lights = tree()
    fuji, clouds, puffs, torii = scenery()

    shows = [burst(0.1, 330, 130, "peony", "red", "gold", 1.1), burst(0.9, 820, 105, "willow", "gold", None, 1.15),
             burst(2.0, 565, 170, "ring", "cyan", "pink", 1.05), burst(2.9, 210, 190, "palm", "violet", "pink", 1.1),
             burst(3.5, 930, 190, "peony", "green", "blue", .95), burst(4.6, 640, 105, "peony", "pink", "violet", 1.25),
             burst(5.5, 360, 165, "willow", "gold", "red", 1.05), burst(6.0, 850, 150, "ring", "blue", "gold", 1.1),
             burst(7.0, 180, 120, "peony", "cyan", "green", .9), burst(7.3, 1010, 115, "palm", "red", "gold", 1.0),
             # a second battery, so the sky is never empty
             burst(0.5, 110, 140, "peony", "violet", "cyan", .8), burst(1.4, 600, 95, "palm", "gold", "red", 1.1),
             burst(2.4, 1040, 95, "peony", "gold", "pink", .8), burst(2.6, 420, 85, "ring", "green", "gold", .8),
             burst(3.9, 480, 210, "peony", "blue", "cyan", .6), burst(4.9, 1020, 140, "willow", "gold", None, .85),
             burst(5.2, 120, 100, "ring", "red", "gold", .8), burst(6.4, 540, 180, "peony", "red", "pink", .8),
             burst(7.6, 700, 120, "willow", "gold", "violet", 1.1)]
    fin, fglow = finale(9.6)
    fin2 = [burst(10.6, 100, 150, "peony", "red", "gold", .55), burst(11.3, 1040, 120, "ring", "cyan", "gold", .55),
            burst(12.6, 110, 210, "palm", "gold", "pink", .55), burst(13.4, 1050, 170, "peony", "green", "gold", .5),
            burst(16.2, 420, 140, "peony", "blue", "pink", .7), burst(16.4, 760, 160, "ring", "gold", "red", .7)]
    fire = "".join(s for s, _ in shows + fin2) + fin
    grads, glow = "", ""
    for i, (t, x, y, c) in enumerate([g for _, g in shows + fin2] + fglow):
        grads += f'<radialGradient id="r{i}"><stop stop-color="{c}" stop-opacity=".5"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
        glow += f'<circle class="g" cx="{x}" cy="{y}" r="240" fill="url(#r{i})" style="animation-delay:{t:.2f}s"/>'

    # sparkler: four random exposures cycling quickly
    sx, sy, sp = spark[0] / CW, spark[1] / CH, ""
    for k in range(4):
        cells = [(int(sx), int(sy), "@", "#ffffff")]
        for _ in range(26):
            a, r = rnd.random() * math.tau, rnd.random() ** .7 * 38
            cells.append((int(sx + math.cos(a) * r / CW), int(sy + math.sin(a) * r / CH), "*" if r < 14 else rnd.choice("+x'."), "#fff3c0" if r < 16 else rnd.choice(["#ffc14d", "#ff9a3d"])))
        sp += f'<g class="s{' s0' * (k == 0)}" style="animation-delay:{-k*.12:.2f}s">{text(dedupe(cells))}</g>'

    # paper lanterns drifting up from the river
    fly = ""
    for i, (x, dur, delay) in enumerate([(120, 26, -4), (410, 31, -19), (1040, 33, -26), (560, 36, -31)]):
        c = ["#ffb454", "#ff8f5a", "#ffd27a"][i % 3]
        art = [" .--. ", "(####)", " \\##/ ", "  ''  "]
        cells = [(j, r, ch, "#fff0c0" if ch == "#" else c) for r, row in enumerate(art) for j, ch in enumerate(row)]
        fly += f'<g transform="translate({x})"><g class="l" style="animation-duration:{dur}s;animation-delay:{delay}s"><circle cx="18" cy="18" r="42" fill="url(#lan)"/>{text(cells)}</g></g>'

    tx, ty = tail
    jx, jy = jets
    body = f'''<rect width="{W}" height="{H}" fill="url(#sky)"/>
{"".join(f'<g class="w{i}">{text(s)}</g>' for i, s in enumerate(stars))}
<g class="star"><path d="M0 0L-130 -46" stroke="url(#tailg)" stroke-width="3" stroke-linecap="round"/><circle r="3" fill="#fff"/></g>
{fuji}<g class="cl">{clouds}{text(puffs)}</g>
<g opacity=".94">{rects}</g>{text(bld)}<g class="w1">{text(blink)}</g>
<g clip-path="url(#river)"><rect y="{WATER}" width="{W}" height="{H-WATER}" fill="url(#wat)"/>
<use href="#show" transform="translate(0 {WATER*1.5:g}) scale(1 -.5)" opacity=".38"/>
{text(streaks)}{"".join(f'<g class="v{i}">{text(l)}</g>' for i, l in enumerate(waves))}<use href="#torii" transform="translate(0 984) scale(1 -1)" opacity=".25"/></g>
<path d="M0 391H{W}" stroke="#171338" stroke-width="4"/>{train()}
{torii}{fly}<g id="show">{glow}{fire}</g>
{tree_svg}{text(leaves)}<g class="w0">{text(lights)}</g>
{bank_svg}{text(grass)}
<circle cx="{jx}" cy="{jy}" r="80" fill="url(#scr)"/><circle class="s2" cx="{spark[0]}" cy="{spark[1]}" r="70" fill="url(#lan)"/>
{"".join(p.svg)}{text(p.cells())}
<g class="tail" style="transform-origin:{tx}px {ty}px"><g fill="none" stroke-linecap="round"><path d="M{tx} {ty}q-20 0 -20 -15q0 -11 10 -11q8 1 6 8" stroke="#1b1033" stroke-width="13"/><path d="M{tx} {ty}q-20 0 -20 -15q0 -11 10 -11q8 1 6 8" stroke="#a86a4c" stroke-width="9.5"/></g></g>{sp}
{petals(34, W, H)}
<g class="jp" text-anchor="middle">{"".join(f'<text x="1172" y="{38+i*23}">{ch}</text>' for i, ch in enumerate("謹賀新年"))}</g>'''
    pct = lambda s: f"{s/LOOP*100:.3f}%"
    css = f'''text{{font:10px ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono",monospace;white-space:pre}}
.f,.h{{visibility:hidden;animation:f {LOOP:g}s step-end infinite}}.h{{animation-name:h}}
@keyframes f{{0%{{visibility:visible}}{pct(DT)},to{{visibility:hidden}}}}
@keyframes h{{0%{{visibility:visible}}{pct(5)},to{{visibility:hidden}}}}
.g{{opacity:0;animation:g {LOOP:g}s linear infinite}}@keyframes g{{0%{{opacity:1}}{pct(1.6)},to{{opacity:0}}}}
.ta{{animation:t .7s step-end infinite}}.tb{{animation:t .7s -.35s step-end infinite}}@keyframes t{{0%{{opacity:1}}50%,to{{opacity:0}}}}
.w0,.w1,.w2{{animation:w 3s ease-in-out infinite alternate}}.w1{{animation-duration:4.3s;animation-delay:-2s}}.w2{{animation-duration:5.7s;animation-delay:-4s}}@keyframes w{{to{{opacity:.25}}}}
.v0,.v1,.v2{{animation:v 5s ease-in-out infinite alternate}}.v1{{animation-duration:7s;animation-direction:alternate-reverse}}.v2{{animation-duration:9s;animation-delay:-3s}}@keyframes v{{0%{{transform:translateX(-14px)}}to{{transform:translateX(14px)}}}}
.s{{opacity:0;animation:s .48s step-end infinite}}@keyframes s{{0%{{opacity:1}}25%,to{{opacity:0}}}}
.s2{{animation:w .3s infinite alternate}}
.l{{animation:l 30s linear infinite}}@keyframes l{{0%{{transform:translate(0,430px);opacity:0}}8%{{opacity:1}}80%{{opacity:.8}}to{{transform:translate(50px,-50px);opacity:0}}}}
.a{{font-family:ui-monospace,Menlo,Consolas,monospace}}
.jp text{{font:bold 21px "Hiragino Mincho ProN","Yu Mincho","Noto Serif CJK JP","Noto Serif JP",serif;fill:#ffe6f3}}
.zap{{opacity:0;animation:zap 4.5s step-end infinite}}@keyframes zap{{0%{{opacity:1}}2%{{opacity:.2}}4%{{opacity:1}}8%,to{{opacity:0}}}}
.pt{{animation:pt 12s linear infinite}}@keyframes pt{{0%{{transform:none;opacity:0}}10%{{opacity:1}}35%{{transform:translate(-90px,130px) rotate(200deg) scaleY(.5)}}65%{{transform:translate(-150px,270px) rotate(330deg)}}90%{{opacity:.9}}to{{transform:translate(-270px,430px) rotate(620deg) scaleY(.6);opacity:0}}}}
.train{{animation:tr 24s linear infinite}}@keyframes tr{{0%{{transform:translate(-320px,379px)}}70%,to{{transform:translate(1240px,379px)}}}}
.star{{opacity:0;animation:st 9s linear infinite}}@keyframes st{{0%{{opacity:0;transform:translate(520px,20px)}}1%{{opacity:1}}7%{{opacity:1}}9%,to{{opacity:0;transform:translate(1010px,193px)}}}}
.cl{{animation:cl 40s ease-in-out infinite alternate}}@keyframes cl{{0%{{transform:translateX(-22px)}}to{{transform:translateX(26px)}}}}
.tail{{animation:q .35s ease-in-out infinite alternate}}@keyframes q{{0%{{transform:rotate(-12deg)}}to{{transform:rotate(22deg)}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.k{{visibility:visible}}.train{{transform:translate(500px,379px)}}.tb{{opacity:0}}.s0{{opacity:1}}.l{{transform:translate(0,250px)}}}}
'''
    css += "".join(f".{k}{{fill:{c}}}" for c, k in COL.items())
    defs = f'''<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#04040f"/><stop offset=".3" stop-color="#0b0a26"/><stop offset=".47" stop-color="#1e1442"/><stop offset=".59" stop-color="#4a2458"/></linearGradient>
<linearGradient id="wat" x2="0" y2="1"><stop stop-color="#2a1c4a"/><stop offset=".25" stop-color="#141232"/><stop offset=".6" stop-color="#070a1e"/></linearGradient>
<radialGradient id="lan"><stop stop-color="#ffa63d" stop-opacity=".45"/><stop offset="1" stop-color="#ffa63d" stop-opacity="0"/></radialGradient>
<radialGradient id="scr"><stop stop-color="#7ad7ff" stop-opacity=".5"/><stop offset="1" stop-color="#7ad7ff" stop-opacity="0"/></radialGradient>
<linearGradient id="fuji" x2="0" y2="1"><stop stop-color="#241a4a"/><stop offset="1" stop-color="#3a2050"/></linearGradient>
<linearGradient id="cloud" gradientUnits="userSpaceOnUse" x2="0" y1="270" y2="410"><stop stop-color="#4a3068"/><stop offset=".45" stop-color="#2e1f50"/><stop offset="1" stop-color="#24183f"/></linearGradient>
<linearGradient id="tailg" x1="1" y1="1" x2="0" y2="0"><stop stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="river"><path d="M0 {WATER}H{W}V{H}H0z"/></clipPath><clipPath id="all"><rect width="{W}" height="{H}" rx="14"/></clipPath>{grads}'''
    return svg(W, H, f"Happy New Year {YEAR}: anime-style ASCII fireworks over a river with Mt Fuji and a torii, watched from the bank by Doctor Doom, Thor, Iron Man, Captain America, Reed Richards, Zoro and a shiba", css, defs, body)


def svg(w, h, title, css, defs, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img"><title>{escape(title)}</title>'
            f'<style>{css}</style><defs>{defs}</defs><g clip-path="url(#all)">{body}</g></svg>\n')


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    out = OUT / "new-year.svg"
    out.write_text(hero())
    print(out.name, f"{out.stat().st_size / 1024:.0f} KB")
