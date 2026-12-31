#!/usr/bin/env python3
"""Draws the README art: a New Year's Eve riverbank made of coloured ASCII.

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
        blds = [(12 + i * 3, 3, 1 + round(10 * math.sqrt(sum(w) / top)), w) for i, w in enumerate(weeks)]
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
                col = rnd.choice(["#1d3a6e", "#27508a", "#18305e", "#3a6ea8"])
                for i in range(n):
                    layers[y % 3].append((x + i, y, rnd.choice("~~~-"), col))
            x += n + rnd.randint(1, 5)
    return layers


# ---------------------------------------------------------------- the near bank
class Parts:
    """Shapes that are emitted as SVG and also rasterised, so ASCII texture can follow them."""
    S = 2

    def __init__(self):
        self.svg, self.cols = [], []
        self.im = Image.new("I", (W * self.S, H * self.S), 0)
        self.d = ImageDraw.Draw(self.im)

    def _id(self, c):
        self.cols.append(c)
        return len(self.cols), mix(c, "#05060f", .55)

    def ell(self, x, y, rx, ry, c):
        i, f = self._id(c)
        self.svg.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{f}"/>')
        self.d.ellipse([v * self.S for v in (x - rx, y - ry, x + rx, y + ry)], fill=i)

    def poly(self, pts, c):
        i, f = self._id(c)
        self.svg.append(f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}Z" fill="{f}" stroke="{f}" stroke-width="3" stroke-linejoin="round"/>')
        self.d.polygon([(x * self.S, y * self.S) for x, y in pts], fill=i)

    def limb(self, pts, w, c):
        i, f = self._id(c)
        self.svg.append(f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}" fill="none" stroke="{f}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
        self.d.line([(x * self.S, y * self.S) for x, y in pts], fill=i, width=w * self.S, joint="curve")
        for x, y in pts:
            self.d.ellipse([(x - w / 2) * self.S, (y - w / 2) * self.S, (x + w / 2) * self.S, (y + w / 2) * self.S], fill=i)

    def cells(self):
        px, out = self.im.load(), []
        at = lambda x, y: px[int((x * CW + 3) * self.S), int((y * CH + 5) * self.S)] if 0 <= y < ROWS else 0
        for y in range(ROWS):
            for x in range(COLS):
                if (i := at(x, y)):
                    c = self.cols[i - 1]
                    rim = not at(x, y - 1)              # top edges catch the firework light
                    out.append((x, y, rnd.choice("@#%&" if rim else "#%*+=:"), mix(c, "#fff1d0", .55) if rim else c))
        return out


SKIN, HAIR = "#a8704f", "#3a2c3f"


def ground(x):
    return BANK + 9 * math.sin(x / 130) + 5 * math.sin(x / 47 + 1)


def back_view(p, x, top, legs, hair=HAIR, long=False, lean=0):
    """Someone sitting on the grass, seen from behind, looking at the sky."""
    g = ground(x) + 14
    p.poly([(x - 34, g), (x - 25, g - 15), (x + 25, g - 15), (x + 34, g)], legs)
    p.poly([(x - 21, g), (x - 25 + lean, g - 50), (x - 13 + lean, g - 63), (x + 13 + lean, g - 63), (x + 25 + lean, g - 50), (x + 21, g)], top)
    hx = x + lean * 1.5
    p.limb([(hx, g - 66), (hx, g - 70)], 10, SKIN)
    p.ell(hx, g - 84, 14, 16, hair)
    if long:
        p.poly([(hx - 14, g - 84), (hx + 14, g - 84), (hx + 16, g - 44), (hx - 16, g - 44)], hair)
    return g


def people():
    p = Parts()
    # 1. two friends, one pointing at the sky
    g = back_view(p, 180, "#c4574e", "#3d4f86")
    p.limb([(200, g - 54), (222, g - 76), (236, g - 106)], 9, "#c4574e")
    p.ell(238, g - 113, 5, 6, SKIN)
    back_view(p, 268, "#3f9c8c", "#5a4a78", hair="#5a3326", long=True)
    # 2. a couple leaning on each other
    g = back_view(p, 470, "#d9a441", "#38507c", lean=5)
    back_view(p, 522, "#b05a9c", "#40406e", hair="#2f2238", long=True, lean=-6)
    p.limb([(490, g - 50), (522, g - 38), (546, g - 34)], 10, "#d9a441")
    # 3. someone shipping code at midnight, in profile
    x = 735; g = ground(x) + 14
    p.poly([(x - 20, g), (x - 24, g - 38), (x - 12, g - 60), (x + 8, g - 58), (x + 14, g - 30), (x + 14, g)], "#5b78c9")
    p.limb([(x, g - 7), (x + 44, g - 26), (x + 62, g - 4)], 15, "#4a4668")
    p.limb([(x + 2, g - 64), (x + 1, g - 68)], 10, SKIN)
    p.ell(x + 5, g - 82, 13, 15, SKIN)
    p.ell(x - 1, g - 86, 14, 14, HAIR)
    p.limb([(x, g - 50), (x + 18, g - 30), (x + 42, g - 38)], 9, "#5b78c9")
    p.limb([(x + 34, g - 34), (x + 62, g - 34)], 5, "#ffffff")
    p.limb([(x + 63, g - 35), (x + 76, g - 66)], 6, "#c8f0ff")
    laptop = (x + 69, g - 56)
    # 4. a dog, very calm about all this
    x = 862; g = ground(x) + 14
    p.poly([(x - 20, g), (x - 15, g - 28), (x - 1, g - 44), (x + 13, g - 38), (x + 15, g)], "#b98a56")
    p.ell(x + 7, g - 52, 11, 10, "#b98a56")
    p.ell(x + 18, g - 49, 8, 5, "#cfa777")
    p.poly([(x - 4, g - 56), (x - 7, g - 72), (x + 5, g - 61)], "#8a6038")
    tail = (x - 18, g - 5)
    # 5. a kid with a sparkler
    x = 985; g = ground(x) + 14
    p.limb([(x - 7, g - 26), (x - 9, g - 2)], 10, "#3b4a7c")
    p.limb([(x + 7, g - 26), (x + 9, g - 2)], 10, "#3b4a7c")
    p.poly([(x - 13, g - 24), (x - 13, g - 56), (x + 13, g - 56), (x + 13, g - 24)], "#e07a3f")
    p.limb([(x - 13, g - 52), (x - 25, g - 32)], 8, "#e07a3f")
    p.limb([(x + 12, g - 52), (x + 28, g - 72)], 8, "#e07a3f")
    p.ell(x, g - 73, 13, 14, HAIR)
    p.ell(x, g - 88, 6, 5, "#e0503f")                    # bobble hat
    p.limb([(x + 30, g - 76), (x + 38, g - 98)], 2, "#c9c9d8")
    return p, laptop, tail, (x + 39, g - 102)


def bank():
    pts = [(x, round(ground(x), 1)) for x in range(0, W + 1, 20)]
    svg = f'<path d="M0 {H}L{"L".join(f"{x} {y}" for x, y in pts)}L{W} {H}Z" fill="#0a1512"/>'
    cells = []
    for x in range(COLS):
        top = int(ground(x * CW) // CH)
        for y in range(top, ROWS):
            d = y - top
            if d == 0:
                cells.append((x, y, rnd.choice("\\|/,;|'"), rnd.choice(["#5f9a5a", "#7cb56a", "#48804c"])))
            elif rnd.random() < .8 - d * .05:
                cells.append((x, y, rnd.choice("|/\\;:,.\"'"), rnd.choice(["#2f5c3a", "#264c32", "#3a6b42"] if d < 4 else ["#1d3a29", "#183022"])))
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
    svg += [f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="#0c1a1a"/>' for x, y, a, b in blobs]
    for y in range(ROWS):
        for x in range(COLS):
            v = max(1 - ((x * CW + 3 - a) / c) ** 2 - ((y * CH + 5 - b) / d) ** 2 for a, b, c, d in blobs)
            if v > 0 and rnd.random() < .55 + v:
                if rnd.random() < .05:
                    lights.append((x, y, "o", rnd.choice(["#ffd76a", "#ff7a7a", "#7ae0ff", "#b58aff"])))
                else:
                    cells.append((x, y, rnd.choice("&%@*8"), rnd.choice(["#24523f", "#2f6a4a", "#1c4036", "#3c7d55"])))
    return "".join(svg), cells, lights


# ---------------------------------------------------------------- fireworks
HUES = {"red": "#ff4d5e", "gold": "#ffc14d", "cyan": "#4de1ff", "violet": "#b07aff",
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
            dx, dy = x * CW + 3 - 88, y * CH + 5 - 80
            if math.hypot(dx, dy) < 42 and math.hypot(dx - 20, dy + 9) > 38:
                moon.append((x, y, rnd.choice("@O0&"), rnd.choice(["#fff2cc", "#f2dca0", "#ffe9b0"])))
    rects, bld, blink, streaks = city(weeks)
    waves = water()
    p, laptop, tail, spark = people()
    bank_svg, grass = bank()
    tree_svg, leaves, lights = tree()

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
        sp += f'<g class="s" style="animation-delay:{-k*.12:.2f}s">{text(dedupe(cells))}</g>'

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
{"".join(f'<g class="w{i}">{text(s)}</g>' for i, s in enumerate(stars))}{text(moon)}
{rects}{text(bld)}<g class="w1">{text(blink)}</g>
<g clip-path="url(#river)"><rect y="{WATER}" width="{W}" height="{H-WATER}" fill="url(#wat)"/>
<use href="#show" transform="translate(0 {WATER*1.5:g}) scale(1 -.5)" opacity=".38"/>
{text(streaks)}{"".join(f'<g class="v{i}">{text(l)}</g>' for i, l in enumerate(waves))}</g>
{fly}<g id="show">{glow}{fire}</g>
{tree_svg}{text(leaves)}<g class="w0">{text(lights)}</g>
{bank_svg}{text(grass)}
<circle cx="{lx-14}" cy="{ly}" r="52" fill="url(#scr)"/><circle class="s2" cx="{spark[0]}" cy="{spark[1]}" r="70" fill="url(#lan)"/>
<g class="tail" style="transform-origin:{tx}px {ty}px"><path d="M{tx} {ty}q-16 -2 -20 -18" fill="none" stroke="#8a6038" stroke-width="6" stroke-linecap="round"/></g>
{"".join(p.svg)}{text(p.cells())}{sp}'''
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
.tail{{animation:q .35s ease-in-out infinite alternate}}@keyframes q{{0%{{transform:rotate(-12deg)}}to{{transform:rotate(22deg)}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.k{{visibility:visible}}.tb{{opacity:0}}.s:last-of-type{{opacity:1}}.l{{transform:translate(0,250px)}}}}
'''
    css += "".join(f".{k}{{fill:{c}}}" for c, k in COL.items())
    defs = f'''<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#050614"/><stop offset=".35" stop-color="#0d0f2e"/><stop offset=".59" stop-color="#33204f"/></linearGradient>
<linearGradient id="wat" x2="0" y2="1"><stop stop-color="#1c1a42"/><stop offset=".6" stop-color="#081026"/></linearGradient>
<radialGradient id="lan"><stop stop-color="#ffa63d" stop-opacity=".45"/><stop offset="1" stop-color="#ffa63d" stop-opacity="0"/></radialGradient>
<radialGradient id="scr"><stop stop-color="#7ad7ff" stop-opacity=".5"/><stop offset="1" stop-color="#7ad7ff" stop-opacity="0"/></radialGradient>
<clipPath id="river"><path d="M0 {WATER}H{W}V{H}H0z"/></clipPath><clipPath id="all"><rect width="{W}" height="{H}" rx="14"/></clipPath>{grads}'''
    return svg(W, H, f"Happy New Year {YEAR}: ASCII fireworks over a river, with friends, a couple, a coder, a dog and a kid with a sparkler on the bank", css, defs, body)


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
        waves += f'<text class="a v{y//14%3}" fill="{rnd.choice(["#1d3a6e","#27508a","#18305e"])}" y="{y}" x="{" ".join(str(i) for i,_ in v)}">{"".join(c for _, c in v)}</text>'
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
@media(prefers-reduced-motion:reduce){*{animation:none!important}}'''
    defs = f'<linearGradient id="wat" x2="0" y2="1"><stop stop-color="#0a1230"/><stop offset="1" stop-color="#070a1c"/></linearGradient><clipPath id="all"><rect width="{w}" height="{h}" rx="12"/></clipPath>{grads}'
    return svg(w, h, "Tech stack on river lanterns: " + ", ".join(n for n, _ in STACK), css, defs, f'<rect width="{w}" height="{h}" fill="url(#wat)"/>{waves}{items}')


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, make in (("new-year.svg", hero), ("lanterns.svg", lanterns)):
        (OUT / name).write_text(make())
        print(name, f"{(OUT / name).stat().st_size / 1024:.0f} KB")
