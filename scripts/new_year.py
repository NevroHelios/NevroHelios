#!/usr/bin/env python3
"""Draws the README art: a New Year's Eve riverbank, half anime, half coloured ASCII.

    python scripts/new_year.py            # writes assets/new-year.svg + assets/lanterns.svg

With GITHUB_TOKEN and GITHUB_REPOSITORY_OWNER set, the skyline is the real contribution
graph: one building per week, taller = busier, lit windows = days with commits.
Without them the city is just a city.

No JavaScript (GitHub strips it): every firework is simulated here, snapped to a
character grid and baked into CSS-toggled frames.
"""
import json, math, os, random, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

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


# ---------------------------------------------------------------- contributions
def contributions():
    token, user = os.getenv("GITHUB_TOKEN"), os.getenv("GITHUB_REPOSITORY_OWNER")
    if not (token and user):
        return None
    q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
           weeks{contributionDays{contributionCount}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": q, "variables": {"u": user}}).encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(f"GitHub API: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [[d["contributionCount"] for d in w["contributionDays"]] for w in weeks][-52:]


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
                col = rnd.choice(["#5a5ac0", "#8a6ad0", "#3f4aa0", "#d080c0"])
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
        return len(self.cols), mix(c, "#1a1038", .3 if tex else .06)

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
                    out.append((x, y, rnd.choice("*+%&" if rim else "#%*+=:"), mix(c, "#fff1f8", .6 if rim else .12)))
        return out


SKIN = "#ffd9c2"


def ground(x):
    return BANK + 9 * math.sin(x / 130) + 5 * math.sin(x / 47 + 1)


def shine(p, hair, y=-104):
    """The zig-zag highlight every anime head is legally required to have."""
    p.raw(0, y, f'<path d="M-13 3L-9 -1L-7 3L-2 -2L1 2L6 -2L8 3L13 1" fill="none" stroke="{mix(hair, "#ffffff", .65)}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')


def spikes(p, hair, nape=True):
    pts = []
    for k in range(15):
        a = math.radians(160 + k * (220 / 14))
        rad = (30 if k % 2 else 21) + (3 if k in (5, 9) else 0)
        pts.append((math.cos(a) * rad, -92 + math.sin(a) * rad))
    pts += [(17, -74), (12, -79), (6, -70), (0, -78), (-6, -70), (-12, -79), (-17, -74)] if nape else [(18, -88), (-18, -88)]
    p.poly(pts, hair, tex=False)


def twintails(p, hair, ribbon):
    for m in (-1, 1):
        p.poly([(m * 16, -106), (m * 32, -110), (m * 43, -92), (m * 42, -66), (m * 48, -46), (m * 33, -56), (m * 28, -80), (m * 18, -94)], hair, tex=False)
        p.poly([(m * 17, -104), (m * 13, -118), (m * 27, -113), (m * 32, -100)], ribbon, tex=False)


def bow(p, y, c):
    p.poly([(0, y), (-19, y - 11), (-19, y + 11)], c)
    p.poly([(0, y), (19, y - 11), (19, y + 11)], c)
    p.ell(0, y, 5, 5, mix(c, "#ffffff", .3), tex=False)


def face(p, eye, smile="open", blink=0.0, dx=0):
    """Front view: big glossy eyes that blink, blush, tiny mouth."""
    p.ell(0, -90, 20, 19, SKIN, tex=False)
    eyes = "".join(f'<g transform="translate({m*8.5+dx} 0)"><ellipse rx="5" ry="6.6" fill="#241436"/><ellipse cy="1.6" rx="3.8" ry="4.6" fill="{eye}"/>'
                   f'<circle cx="-1.6" cy="-2.6" r="2" fill="#fff"/><circle cx="1.8" cy="3" r="1.1" fill="#fff"/><path d="M-6 -4.5Q0 -9.5 6 -4.5" fill="none" stroke="#241436" stroke-width="2.2" stroke-linecap="round"/></g>' for m in (-1, 1))
    lids = "".join(f'<g transform="translate({m*8.5+dx} 0)"><ellipse rx="6.6" ry="8.4" fill="#ffd2bb"/><path d="M-5 1Q0 4.5 5 1" fill="none" stroke="#241436" stroke-width="2" stroke-linecap="round"/></g>' for m in (-1, 1))
    mouth = {"open": f'<path d="M{dx-4} 8.5H{dx+4}Q{dx} 17 {dx-4} 8.5Z" fill="#c8405a"/>',
             "cat": f'<path d="M{dx-5} 9Q{dx-2.5} 13 {dx} 9Q{dx+2.5} 13 {dx+5} 9" fill="none" stroke="#8a3048" stroke-width="1.6" stroke-linecap="round"/>'}[smile]
    blush = "".join(f'<ellipse cx="{m*13.5+dx}" cy="7" rx="4" ry="2.3" fill="#ff7f96" opacity=".65"/>' for m in (-1, 1))
    p.raw(0, -87, f'{blush}{eyes}<g class="lid" style="animation-delay:{-blink}s">{lids}</g>{mouth}')


def bangs(p, hair):
    p.poly([(-22, -84), (-23, -100), (-13, -113), (2, -116), (15, -111), (23, -99), (22, -84), (17, -96), (12, -89), (8, -98), (2, -90), (-3, -99), (-9, -90), (-14, -98)], hair, tex=False)


def seated(p, top, legs):
    p.poly([(-36, 0), (-27, -16), (27, -16), (36, 0)], legs)
    p.poly([(-20, -2), (-24, -48), (-13, -64), (13, -64), (24, -48), (20, -2)], top)
    p.limb([(0, -66), (0, -72)], 9, SKIN, tex=False)


def people():
    p = Parts()
    # 1. spiky-haired friend yelling at the sky
    p.at(150, 1.2)
    seated(p, "#ff5d73", "#4a5fc0")
    p.limb([(18, -56), (38, -78), (46, -108)], 9, "#ff5d73")
    p.ell(48, -114, 6, 6, SKIN, tex=False)
    p.limb([(-15, -64), (15, -64)], 8, "#ffe27a")                     # scarf, tail in the wind
    p.raw(-14, -62, f'<g class="scarf"><path d="M0 -4Q-16 -12 -26 -2T-48 -6L-46 6Q-34 12 -24 8T0 5Z" fill="#f5cf62" stroke="{p.INK}" stroke-width="1.5"/></g>')
    p.ell(0, -92, 20, 20, "#ffb347", tex=False, ink=0)
    spikes(p, "#ffb347"); shine(p, "#ffb347")
    # 2. cat-eared friend looking back at whoever is reading this
    p.at(262, 1.2)
    p.poly([(-20, -104), (-29, -84), (-31, -30), (-20, -22), (20, -22), (31, -30), (29, -84), (20, -104)], "#7fd8ff", tex=False)
    seated(p, "#8f7bff", "#3f3a80")
    p.limb([(-19, -52), (-24, -30), (-6, -20)], 8, "#8f7bff")
    p.limb([(19, -52), (24, -30), (6, -20)], 8, "#8f7bff")
    face(p, "#3fb8ff", "cat", 1.2)
    for m in (-1, 1):
        p.poly([(m * 6, -110), (m * 19, -130), (m * 23, -102)], "#7fd8ff", tex=False)
        p.poly([(m * 11, -111), (m * 18, -122), (m * 20, -106)], "#ff9fc4", tex=False, ink=0)
        p.limb([(m * 21, -96), (m * 25, -72), (m * 22, -52)], 6, "#7fd8ff", tex=False)
    bangs(p, "#7fd8ff"); shine(p, "#7fd8ff", -108)
    # 3. a couple in yukata, leaning in
    p.at(488, 1.2)
    seated(p, "#3f62c8", "#34509f")
    p.poly([(-23, -34), (23, -34), (22, -22), (-22, -22)], "#e8e2ff", tex=False)
    p.o = (p.o[0] + 7, *p.o[1:])
    p.ell(0, -92, 20, 20, "#5b4b8f", tex=False, ink=0)
    spikes(p, "#5b4b8f"); shine(p, "#5b4b8f")
    p.at(549, 1.2)
    seated(p, "#ff8fc0", "#e070a8")
    p.poly([(-23, -40), (23, -40), (22, -20), (-22, -20)], "#ffe08a", tex=False)
    bow(p, -30, "#ff5d8a")
    p.o = (p.o[0] - 9, *p.o[1:])
    p.ell(0, -92, 20, 21, "#c86a5a", tex=False)
    p.ell(3, -118, 11, 10, "#c86a5a", tex=False)                      # bun + hairpin
    p.raw(3, -118, '<path d="M-16 5L16 -7" stroke="#ffe08a" stroke-width="2.4" stroke-linecap="round"/><g fill="#ff7ab0"><circle cx="16" cy="-10" r="4"/><circle cx="20" cy="-5" r="4"/><circle cx="13" cy="-4" r="4"/></g><circle cx="16.5" cy="-6.5" r="2" fill="#fff3b0"/>')
    shine(p, "#c86a5a", -100)
    # 4. the coder: headphones on, still shipping
    p.at(745, 1.2)
    p.poly([(-38, 0), (-30, -17), (30, -17), (38, 0)], "#3a3f78")
    p.poly([(-20, -12), (-24, -48), (-12, -64), (12, -64), (24, -48), (20, -12)], "#3ecfb0")
    p.limb([(0, -64), (0, -74)], 9, SKIN, tex=False)
    p.ell(0, -92, 21, 20, "#e8ecff", tex=False)
    face(p, "#b04dff", "open", 2.9)
    spikes(p, "#e8ecff", nape=False)
    bangs(p, "#e8ecff"); shine(p, "#9fb0ff", -107)
    p.raw(0, -92, f'<path d="M-22 0A22 24 0 0 1 22 0" fill="none" stroke="#ff5d8a" stroke-width="5"/><g fill="#ff5d8a" stroke="{p.INK}" stroke-width="1.5"><rect x="-28" y="-8" width="9" height="18" rx="4"/><rect x="19" y="-8" width="9" height="18" rx="4"/></g>')
    p.limb([(-20, -50), (-27, -28), (-16, -14)], 8, "#3ecfb0")
    p.limb([(20, -50), (27, -28), (16, -14)], 8, "#3ecfb0")
    p.poly([(-25, -38), (25, -38), (28, -5), (-28, -5)], "#c9d4f5", tex=False)
    p.raw(0, -21, '<text class="a" text-anchor="middle" y="5" fill="#5a4bb0" style="font-size:15px;font-weight:bold">&lt;/&gt;</text>')
    p.at(745, 1.2); laptop = p.pt(0, -58)
    # 5. shiba
    p.at(866, 1.15); tail = p.pt(-17, -14)
    p.poly([(-20, 0), (-19, -24), (-10, -40), (10, -40), (19, -24), (20, 0)], "#f0a050")
    p.ell(0, -13, 10, 14, "#fff3e2", tex=False, ink=0)
    for m in (-1, 1):
        p.poly([(m * 5, -66), (m * 18, -80), (m * 21, -56)], "#f0a050", tex=False)
        p.ell(m * 8, -2, 6, 4, "#fff3e2", tex=False)
    p.ell(0, -52, 22, 18, "#f0a050", tex=False)
    p.ell(-11, -46, 9, 8, "#fff3e2", tex=False, ink=0); p.ell(11, -46, 9, 8, "#fff3e2", tex=False, ink=0); p.ell(0, -44, 9, 8, "#fff3e2", tex=False, ink=0)
    p.raw(0, -52, '<g fill="none" stroke="#2a1830" stroke-width="2.2" stroke-linecap="round"><path d="M-12 -1Q-8.5 -5.5 -5 -1M5 -1Q8.5 -5.5 12 -1M-4.5 9Q-2 12 0 9Q2 12 4.5 9"/></g><ellipse cy="5" rx="3" ry="2.2" fill="#2a1830"/><g fill="#ff7f96" opacity=".6"><ellipse cx="-14" cy="5" rx="3.5" ry="2"/><ellipse cx="14" cy="5" rx="3.5" ry="2"/></g>')
    p.limb([(-13, -33), (13, -33)], 5, "#e0405a", tex=False)
    # 6. twin-tailed kid with a sparkler
    p.at(985, 1.15)
    twintails(p, "#ff8fd0", "#ffe27a")
    for m in (-1, 1):
        p.limb([(m * 7, -22), (m * 8, -4)], 8, SKIN, tex=False)
        p.limb([(m * 8, -8), (m * 9, -2)], 9, "#5a4bb0", tex=False)
    p.poly([(-11, -66), (11, -66), (24, -20), (-24, -20)], "#fff0f8")
    p.poly([(-13, -66), (13, -66), (8, -52), (0, -57), (-8, -52)], "#4f63d8", tex=False)
    p.ell(0, -56, 4, 4, "#ff5d73", tex=False)
    p.limb([(-13, -60), (-27, -44), (-22, -34)], 7, "#fff0f8")
    p.limb([(13, -60), (30, -66), (40, -82)], 7, "#fff0f8")
    p.ell(41, -85, 5, 5, SKIN, tex=False)
    face(p, "#ff4d9a", "open", .3)
    bangs(p, "#ff8fd0"); shine(p, "#ff8fd0", -108)
    p.limb([(42, -86), (50, -112)], 2, "#e8e8f8", tex=False, ink=0)
    return p, laptop, tail, p.pt(51, -116)


def scenery():
    """Mt Fuji, big summer-film clouds and a torii standing in the river."""
    fuji = ('<path d="M470 400Q640 350 718 268Q730 262 742 266Q756 261 768 268Q850 352 1020 400Z" fill="url(#fuji)"/>'
            '<path d="M718 268Q730 262 742 266Q756 261 768 268L800 302L786 298L778 314L764 298L750 318L738 299L722 314L712 298L690 300Z" fill="#ffe3f2" opacity=".9"/>')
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
                cells.append((x, y, rnd.choice("oO0()~" if v < .35 else ".:~"), mix("#ffc9e4", "#8a5ab8", min(1, max(0, (py - 270) / 130)))))
    torii = """<g id="torii" stroke="#3a1030" stroke-width="1.5"><path d="M326 492L334 404H345L341 492ZM419 492L415 404H426L434 492Z" fill="#d8344e"/><path d="M322 422H438V432H322Z" fill="#e8405a"/><path d="M306 388Q380 402 454 388L450 404Q380 414 310 404Z" fill="#f04a62"/><path d="M302 380Q380 396 458 380L455 389Q380 403 305 389Z" fill="#3a2050"/><path d="M372 407H388V424H372Z" fill="#ffd27a"/></g>"""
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


def bubble(x, y, s, t, c="#5a3a8a"):
    w = len(s) * 9.2 + 18
    return (f'<g transform="translate({x} {y})"><g class="say" style="animation-delay:{t}s"><path d="M{-w/2:.0f} -30h{w:.0f}q8 0 8 8v12q0 8 -8 8h{-w/2+8:.0f}l-9 10l-3 -10h{-w/2+4:.0f}q-8 0 -8 -8v-12q0 -8 8 -8z" fill="#fff6fc"/>'
            f'<text class="a" text-anchor="middle" y="-11" fill="{c}" style="font-size:15px;font-weight:bold">{escape(s)}</text></g></g>')


def bank():
    pts = [(x, round(ground(x), 1)) for x in range(0, W + 1, 20)]
    svg = f'<path d="M0 {H}L{"L".join(f"{x} {y}" for x, y in pts)}L{W} {H}Z" fill="#0e2432"/>'
    cells = []
    for x in range(COLS):
        top = int(ground(x * CW) // CH)
        for y in range(top, ROWS):
            d = y - top
            if d == 0:
                cells.append((x, y, rnd.choice("\\|/,;|'"), rnd.choice(["#5fd0a0", "#8df0b0", "#3fa890"])))
            elif rnd.random() < .8 - d * .05:
                cells.append((x, y, rnd.choice("|/\\;:,.\"'"), rnd.choice(["#2f7a70", "#276460", "#3f9080"] if d < 4 else ["#1f4c56", "#1a3e4c"])))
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
    svg += [f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="#8a3a78"/>' for x, y, a, b in blobs]
    for y in range(ROWS):
        for x in range(COLS):
            v = max(1 - ((x * CW + 3 - a) / c) ** 2 - ((y * CH + 5 - b) / d) ** 2 for a, b, c, d in blobs)
            if v > 0 and rnd.random() < .55 + v:
                if rnd.random() < .05:
                    lights.append((x, y, "o", rnd.choice(["#ffd76a", "#ff7a7a", "#7ae0ff", "#b58aff"])))
                else:
                    cells.append((x, y, rnd.choice("&%@*8o"), rnd.choice(["#ff9ccb", "#ffb7d9", "#e878b0", "#ffd9ec"])))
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
    weeks = contributions()
    stars = [[], [], []]
    for _ in range(230):
        x, y = rnd.randrange(COLS), int(rnd.random() ** 1.3 * 34)
        stars[rnd.randrange(3)].append((x, y, rnd.choice("....''+*"), rnd.choice(["#7f8ac4", "#c9d2ff", "#5a659e", "#ffe6b8"])))
    moon = []
    for y in range(ROWS):
        for x in range(COLS):
            dx, dy = x * CW + 3 - 112, y * CH + 5 - 112
            if (q := math.hypot(dx, dy)) < 76:
                crater = min(math.hypot(dx - a, dy - b) - c for a, b, c in ((-25, -20, 18), (22, 12, 22), (-18, 34, 12), (30, -36, 10))) < 0
                if crater or q > 66 or rnd.random() < .35:
                    moon.append((x, y, rnd.choice("oO0" if crater else ".:+"), "#e8b8d8" if crater else "#fff8e8"))
    rects, bld, blink, streaks = city(weeks)
    waves = water()
    p, laptop, tail, spark = people()
    bank_svg, grass = bank()
    tree_svg, leaves, lights = tree()
    fuji, clouds, puffs, torii = scenery()

    shows = [burst(0.1, 330, 130, "peony", "red", "gold", 1.1), burst(0.9, 820, 105, "willow", "gold", None, 1.15),
             burst(2.0, 565, 170, "ring", "cyan", "pink", 1.05), burst(2.9, 210, 190, "palm", "violet", "pink", 1.1),
             burst(3.5, 930, 190, "peony", "green", "blue", .95), burst(4.6, 640, 105, "peony", "pink", "violet", 1.25),
             burst(5.5, 360, 165, "willow", "gold", "red", 1.05), burst(6.0, 850, 150, "ring", "blue", "gold", 1.1),
             burst(7.0, 180, 120, "peony", "cyan", "green", .9), burst(7.3, 1010, 115, "palm", "red", "gold", 1.0)]
    fin, fglow = finale(9.6)
    fin2 = [burst(16.2, 420, 140, "peony", "blue", "pink", .7), burst(16.4, 760, 160, "ring", "gold", "red", .7)]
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
    for i, (x, dur, delay) in enumerate([(120, 26, -4), (410, 31, -19), (690, 28, -11), (1040, 33, -26), (560, 36, -31)]):
        c = ["#ffb454", "#ff8f5a", "#ffd27a"][i % 3]
        art = [" .--. ", "(####)", " \\##/ ", "  ''  "]
        cells = [(j, r, ch, "#fff0c0" if ch == "#" else c) for r, row in enumerate(art) for j, ch in enumerate(row)]
        fly += f'<g transform="translate({x})"><g class="l" style="animation-duration:{dur}s;animation-delay:{delay}s"><circle cx="18" cy="18" r="42" fill="url(#lan)"/>{text(cells)}</g></g>'

    tx, ty = tail
    lx, ly = laptop
    body = f'''<rect width="{W}" height="{H}" fill="url(#sky)"/>
{"".join(f'<g class="w{i}">{text(s)}</g>' for i, s in enumerate(stars))}
<circle cx="112" cy="112" r="190" fill="url(#halo)"/><circle cx="112" cy="112" r="76" fill="#ffe6d8"/>{text(moon)}
<g class="star"><path d="M0 0L-130 -46" stroke="url(#tailg)" stroke-width="3" stroke-linecap="round"/><circle r="3" fill="#fff"/></g>
{fuji}<g class="cl">{clouds}{text(puffs)}</g>
<g opacity=".94">{rects}</g>{text(bld)}<g class="w1">{text(blink)}</g>
<g clip-path="url(#river)"><rect y="{WATER}" width="{W}" height="{H-WATER}" fill="url(#wat)"/>
<use href="#show" transform="translate(0 {WATER*1.5:g}) scale(1 -.5)" opacity=".38"/>
{text(streaks)}{"".join(f'<g class="v{i}">{text(l)}</g>' for i, l in enumerate(waves))}<use href="#torii" transform="translate(0 984) scale(1 -1)" opacity=".28"/></g>
<path d="M0 391H{W}" stroke="#171338" stroke-width="4"/>{train()}
{torii}{fly}<g id="show">{glow}{fire}</g>
{tree_svg}{text(leaves)}<g class="w0">{text(lights)}</g>
{bank_svg}{text(grass)}
<circle cx="{lx}" cy="{ly}" r="80" fill="url(#scr)"/><circle class="s2" cx="{spark[0]}" cy="{spark[1]}" r="70" fill="url(#lan)"/>
<g class="tail" style="transform-origin:{tx}px {ty}px"><g fill="none" stroke-linecap="round"><path d="M{tx} {ty}q-20 0 -20 -15q0 -11 10 -11q8 1 6 8" stroke="#1b1033" stroke-width="13"/><path d="M{tx} {ty}q-20 0 -20 -15q0 -11 10 -11q8 1 6 8" stroke="#e8954a" stroke-width="9.5"/></g></g>
{"".join(p.svg)}{text(p.cells())}{sp}
{petals(34, W, H)}
{bubble(205, 400, "SUGOI!!", 1.2)}{bubble(262, 400, "=^.^=", 7.2)}{bubble(520, 405, "<3 <3", 5, c="#e0407a")}{bubble(745, 400, "git push", 3.2)}{bubble(745, 400, "\\(^o^)/", 11)}{bubble(866, 455, "wan!", 8.4)}{bubble(985, 398, "\\(>w<)/", 11.4)}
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
.lid{{opacity:0;animation:lid 4.6s step-end infinite}}@keyframes lid{{0%{{opacity:1}}3%,to{{opacity:0}}}}
.scarf{{animation:sc 1.1s ease-in-out infinite alternate}}@keyframes sc{{0%{{transform:rotate(-7deg)}}to{{transform:rotate(9deg) scaleX(1.08)}}}}
.say{{opacity:0;animation:say {LOOP:g}s infinite}}@keyframes say{{0%{{opacity:0;transform:scale(.3)}}1.5%{{opacity:1;transform:scale(1.12)}}2.5%{{transform:none}}14%{{opacity:1;transform:none}}15.5%,to{{opacity:0;transform:translateY(-8px)}}}}
.pt{{animation:pt 12s linear infinite}}@keyframes pt{{0%{{transform:none;opacity:0}}10%{{opacity:1}}35%{{transform:translate(-90px,130px) rotate(200deg) scaleY(.5)}}65%{{transform:translate(-150px,270px) rotate(330deg)}}90%{{opacity:.9}}to{{transform:translate(-270px,430px) rotate(620deg) scaleY(.6);opacity:0}}}}
.train{{animation:tr 24s linear infinite}}@keyframes tr{{0%{{transform:translate(-320px,379px)}}70%,to{{transform:translate(1240px,379px)}}}}
.star{{opacity:0;animation:st 9s linear infinite}}@keyframes st{{0%{{opacity:0;transform:translate(520px,20px)}}1%{{opacity:1}}7%{{opacity:1}}9%,to{{opacity:0;transform:translate(1010px,193px)}}}}
.cl{{animation:cl 40s ease-in-out infinite alternate}}@keyframes cl{{0%{{transform:translateX(-22px)}}to{{transform:translateX(26px)}}}}
.tail{{animation:q .35s ease-in-out infinite alternate}}@keyframes q{{0%{{transform:rotate(-12deg)}}to{{transform:rotate(22deg)}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.k{{visibility:visible}}.train{{transform:translate(500px,379px)}}.tb{{opacity:0}}.s0{{opacity:1}}.l{{transform:translate(0,250px)}}}}
'''
    css += "".join(f".{k}{{fill:{c}}}" for c, k in COL.items())
    defs = f'''<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0c0d3a"/><stop offset=".3" stop-color="#2a1f6e"/><stop offset=".44" stop-color="#7a3a9c"/><stop offset=".59" stop-color="#ff8fa8"/></linearGradient>
<linearGradient id="wat" x2="0" y2="1"><stop stop-color="#7a4a9c"/><stop offset=".2" stop-color="#3a2f80"/><stop offset=".6" stop-color="#101a4a"/></linearGradient>
<radialGradient id="lan"><stop stop-color="#ffa63d" stop-opacity=".45"/><stop offset="1" stop-color="#ffa63d" stop-opacity="0"/></radialGradient>
<radialGradient id="scr"><stop stop-color="#7ad7ff" stop-opacity=".5"/><stop offset="1" stop-color="#7ad7ff" stop-opacity="0"/></radialGradient>
<radialGradient id="halo"><stop offset=".35" stop-color="#ffd9ec" stop-opacity=".5"/><stop offset="1" stop-color="#ff9fd0" stop-opacity="0"/></radialGradient>
<linearGradient id="fuji" x2="0" y2="1"><stop stop-color="#5a3f9c"/><stop offset="1" stop-color="#b8609c"/></linearGradient>
<linearGradient id="cloud" gradientUnits="userSpaceOnUse" x2="0" y1="270" y2="410"><stop stop-color="#ffb8d8"/><stop offset=".45" stop-color="#c070b8"/><stop offset="1" stop-color="#8a4aa0"/></linearGradient>
<linearGradient id="tailg" x1="1" y1="1" x2="0" y2="0"><stop stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="river"><path d="M0 {WATER}H{W}V{H}H0z"/></clipPath><clipPath id="all"><rect width="{W}" height="{H}" rx="14"/></clipPath>{grads}'''
    return svg(W, H, f"Happy New Year {YEAR}: anime-style ASCII fireworks over a river with Mt Fuji and a torii, watched by friends, a couple in yukata, a coder, a shiba and a kid with a sparkler", css, defs, body)


def svg(w, h, title, css, defs, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img"><title>{escape(title)}</title>'
            f'<style>{css}</style><defs>{defs}</defs><g clip-path="url(#all)">{body}</g></svg>\n')


# ---------------------------------------------------------------- tech lanterns
STACK = [("PyTorch", "#ee6c4d"), ("TensorFlow", "#ff9f43"), ("OpenCV", "#7bd389"), ("NumPy", "#6fa8ff"), ("Pandas", "#b58aff"),
         ("Python", "#ffd166"), ("Go", "#5fd7ee"), ("C++", "#6f9dff"), ("C#", "#b07aff"), ("AArch64", "#62c6d8"),
         ("TypeScript", "#5f9dff"), ("JavaScript", "#ffe066"), ("React", "#6be3ff"), ("HTML5", "#ff7d52"), ("CSS3", "#5aa9ff"),
         ("PostgreSQL", "#7aa7e0"), ("MySQL", "#f2a65a"), ("Neo4j", "#5fd0a8"), ("Flutter", "#66c7ff"), ("CMake", "#ff7a8a")]


def lanterns():
    w, h, cw = 800, 440, 9
    waves = ""
    for y in range(14, h, 14):
        s = "".join(rnd.choice("~~~-   ") if rnd.random() < .5 else " " for _ in range(98))
        v = [(i * 9 - 30, c) for i, c in enumerate(s) if c != " "]
        waves += f'<text class="a v{y//14%3}" fill="{rnd.choice(["#4a4aa0","#6a5ac0","#3a3a88"])}" y="{y}" x="{" ".join(str(i) for i,_ in v)}">{"".join(c for _, c in v)}</text>'
    items, grads = "", ""
    for i, (name, c) in enumerate(STACK):
        x = 80 + (i % 5) * 160 + rnd.randint(-8, 8)
        y = 62 + (i // 5) * 105 + (16 if i % 2 else 0) + rnd.randint(-4, 4)
        grads += f'<radialGradient id="b{i}"><stop stop-color="{c}" stop-opacity=".42"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
        art = [("  .----------.  ", -22), (" /            \\ ", -8), (" \\            / ", 8), ("  '=========='  ", 22)]
        rows = "".join(f'<text class="a" fill="{c}" y="{dy+5}" x="{" ".join(str(j*cw-72) for j, k in enumerate(r) if k != " ")}">{r.replace(" ", "")}</text>' for r, dy in art)
        refl = "".join(f'<text class="a" fill="{c}" opacity="{o}" y="{dy}" x="{" ".join(str(k*cw-n*cw//2) for k in range(n))}">{"~"*n}</text>' for n, dy, o in ((10, 40, .55), (6, 51, .3)))
        items += (f'<g transform="translate({x} {y})"><ellipse class="p" rx="86" ry="50" fill="url(#b{i})" style="animation-delay:-{i*.7:.1f}s"/>{refl}'
                  f'<g class="b" style="animation-delay:-{i*1.3%5:.1f}s"><path d="M-54 -20H54L63 0L54 20H-54L-63 0Z" fill="{mix(c, "#0a0d20", .72)}"/>{rows}'
                  f'<text class="n" y="5">{escape(name)}</text></g></g>')
    css = '''.a{font:15px ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono",monospace}
.n{font:bold 16px ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono",monospace;fill:#fff8e6;text-anchor:middle}
.b{animation:b 3s ease-in-out infinite alternate}@keyframes b{0%{transform:translateY(-3px) rotate(-1.5deg)}to{transform:translateY(3px) rotate(1.5deg)}}
.p{animation:p 2.6s ease-in-out infinite alternate}@keyframes p{0%{opacity:.6}}
.v0,.v1,.v2{animation:v 6s ease-in-out infinite alternate}.v1{animation-duration:8s;animation-direction:alternate-reverse}.v2{animation-delay:-3s}@keyframes v{0%{transform:translateX(-12px)}to{transform:translateX(12px)}}
.pt{animation:pt 12s linear infinite}@keyframes pt{0%{transform:none;opacity:0}10%{opacity:1}50%{transform:translate(-90px,140px) rotate(260deg) scaleY(.5)}90%{opacity:.9}to{transform:translate(-190px,290px) rotate(560deg);opacity:0}}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}'''
    defs = f'<linearGradient id="wat" x2="0" y2="1"><stop stop-color="#3a2470"/><stop offset=".5" stop-color="#1c1c58"/><stop offset="1" stop-color="#101440"/></linearGradient><clipPath id="all"><rect width="{w}" height="{h}" rx="12"/></clipPath>{grads}'
    return svg(w, h, "Tech stack on river lanterns: " + ", ".join(n for n, _ in STACK), css, defs, f'<rect width="{w}" height="{h}" fill="url(#wat)"/>{waves}{items}{petals(16, w, h)}')


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, make in (("new-year.svg", hero), ("lanterns.svg", lanterns)):
        (OUT / name).write_text(make())
        print(name, f"{(OUT / name).stat().st_size / 1024:.0f} KB")
