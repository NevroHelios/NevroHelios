#!/usr/bin/env python3
"""Draws assets/bento.svg: the whole profile as one bento grid.

One SVG rather than several cards, because GitHub strips the CSS needed to line cards up.
Tech logos are from devicon (MIT, see scripts/bento/LICENSE-devicon).
"""
import base64
from datetime import datetime
from html import escape
from pathlib import Path

import github_data

HERE = Path(__file__).resolve().parent
W, GAP, COL = 1200, 16, (1200 - 11 * 16) / 12
TILE, EDGE, INK, SOFT, ACCENT = "#131325", "#2a2947", "#f3efff", "#a5a0c4", "#ff8fc0"
STACK = [("Python", "python"), ("PyTorch", "pytorch"), ("TensorFlow", "tensorflow"), ("OpenCV", "opencv"), ("NumPy", "numpy"),
         ("Pandas", "pandas"), ("C++", "cplusplus"), ("CMake", "cmake"), ("AArch64", "aarch64"), ("Go", "go"),
         ("TypeScript", "typescript"), ("JavaScript", "javascript"), ("React", "react"), ("HTML5", "html5"), ("CSS3", "css3"),
         ("Flutter", "flutter"), ("C#", "csharp"), ("PostgreSQL", "postgresql"), ("MySQL", "mysql"), ("Neo4j", "neo4j")]


def span(col, n):
    return col * (COL + GAP), n * COL + (n - 1) * GAP


def t(x, y, s, size=20, fill=SOFT, weight=400, anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'


def tile(col, n, y, h, body):
    x, w = span(col, n)
    return f'<g transform="translate({x:.1f} {y})"><rect x=".75" y=".75" width="{w-1.5:.1f}" height="{h-1.5}" rx="22" fill="{TILE}" stroke="{EDGE}" stroke-width="1.5"/>{body(w, h)}</g>'


def uri(path, mime):
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def compact(n):
    return f"{n/1000:.2f}".rstrip("0").rstrip(".") + "k" if n >= 1000 else str(n)


def activity(d):
    def body(w, h):
        ms = d["months"][-13:]
        top = max(v for _, v in ms) or 1
        x0, x1, y0, y1 = 330, w - 34, h - 52, 62
        P = [(x0 + i * (x1 - x0) / (len(ms) - 1), y0 - v / top * (y0 - y1)) for i, (_, v) in enumerate(ms)]
        line = f"M{P[0][0]:.1f} {P[0][1]:.1f}"
        for (ax, ay), (bx, by) in zip(P, P[1:]):          # flat tangents: never overshoots the data
            m = (ax + bx) / 2
            line += f"C{m:.1f} {ay:.1f} {m:.1f} {by:.1f} {bx:.1f} {by:.1f}"
        k = max(range(len(ms)), key=lambda i: ms[i][1])
        name = lambda m: datetime.strptime(m, "%Y-%m").strftime("%b")
        out = t(34, 54, "Contributions", 21) + t(32, 134, compact(d["contributions"]), 76, INK, 700)
        out += t(34, 170, "all time", 20)
        out += t(34, h - 34, f"{d['repos']} public repos", 20, INK, 600)
        out += t(x1, 38, "per month, last year", 18, SOFT, 400, "end")
        out += f'<path d="M{x0} {y0}H{x1:.1f}" stroke="{EDGE}" stroke-width="1.5"/>'
        out += f'<path d="{line}L{P[-1][0]:.1f} {y0}L{x0} {y0}Z" fill="url(#area)"/><path class="draw" pathLength="1" d="{line}" fill="none" stroke="{ACCENT}" stroke-width="3" stroke-linecap="round"/>'
        out += f'<circle cx="{P[k][0]:.1f}" cy="{P[k][1]:.1f}" r="6" fill="{ACCENT}" stroke="{TILE}" stroke-width="2.5"/>'
        out += t(P[k][0] - 24, P[k][1] + 6, f"{name(ms[k][0])} peak", 18, INK, 600, "end")
        out += "".join(t(P[i][0], h - 22, name(ms[i][0]), 17, SOFT, 400, "start" if i == 0 else "end" if i == len(ms) - 1 else "middle") for i in range(0, len(ms), 2))
        return out
    return body


def languages(d):
    def body(w, h):
        out = t(34, 54, "Languages, by code size", 21)
        top = d["languages"][0][1] or 1
        for i, (n, p) in enumerate(d["languages"]):
            y = 92 + i * 38
            bar = max(4, p / top * (w - 34 - 220 - 104))
            out += t(34, y + 7, n, 19, INK) + f'<rect class="bar" x="220" y="{y-6}" width="{bar:.1f}" height="13" rx="4" fill="{ACCENT}"/>'
            out += t(220 + bar + 12, y + 7, f"{p:.1f}%", 18)
        return out
    return body


def number(v, label):
    return lambda w, h: t(28, 74, compact(v), 52, INK, 700) + t(29, 108, label, 19)


def meme(w, h):
    return (f'<clipPath id="m"><rect x="1.5" y="1.5" width="{w-3:.1f}" height="{h-3}" rx="21"/></clipPath>'
            f'<image href="{uri(HERE / "bento" / "meme.png", "image/png")}" width="{w:.1f}" height="{h}" preserveAspectRatio="xMidYMid slice" clip-path="url(#m)"/>')


def stack(w, h):
    out, step = t(34, 54, "Stack", 21), (w - 40) / 10
    for i, (n, f) in enumerate(STACK):
        x, y = 20 + step * (i % 10 + .5), 82 + (i // 10) * 116
        out += (f'<rect x="{x-31:.1f}" y="{y}" width="62" height="62" rx="16" fill="#ece9fa"/>'
                f'<image href="{uri(HERE / "bento" / (f + ".svg"), "image/svg+xml")}" x="{x-20:.1f}" y="{y+11}" width="40" height="40"/>' + t(x, y + 87, n, 17, INK, 400, "middle"))
    return out


def main():
    d = github_data.load()
    a, half, s = 288, 136, 326
    r2, r3 = a + GAP, 2 * (a + GAP)
    tiles = tile(0, 9, 0, a, activity(d)) + tile(9, 3, 0, a, meme) + tile(0, 6, r2, a, languages(d))
    cells = [("stars", "stars"), ("commits", "commits, last year"), ("prs", "pull requests"), ("issues", "issues opened")]
    for i, (k, label) in enumerate(cells):
        tiles += tile(6 + (i % 2) * 3, 3, r2 + (i // 2) * (half + GAP), half, number(d[k], label))
    tiles += tile(0, 12, r3, s, stack)
    h = r3 + s
    alt = (f"{compact(d['contributions'])} contributions, {d['stars']} stars, {d['commits']} commits in the last year, "
           f"{d['prs']} pull requests, {d['issues']} issues. Stack: " + ", ".join(n for n, _ in STACK))
    css = ('text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}'
           ".draw{stroke-dasharray:1;animation:d 2.4s ease-out}@keyframes d{0%{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
           "@media(prefers-reduced-motion:reduce){*{animation:none!important}}")
    out = HERE.parent / "assets" / "bento.svg"
    out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" role="img"><title>{escape(alt)}</title><style>{css}</style>'
                   f'<defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="{ACCENT}" stop-opacity=".38"/><stop offset="1" stop-color="{ACCENT}" stop-opacity=".02"/></linearGradient></defs>{tiles}</svg>\n')
    print(out.name, f"{out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
