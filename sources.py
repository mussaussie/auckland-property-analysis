"""Data sources manifest (data/sources.yml) -> Data & Methods diagram, docs/data-sources.svg and the README table.

`python sources.py` regenerates docs/data-sources.svg and the README block; run it whenever data/sources.yml changes and commit
all three together (test_refresh.py fails if they drift)."""
import re
import textwrap
import time
from html import escape
from pathlib import Path

import yaml

ROOT = Path(__file__).parent
YML = ROOT / "data" / "sources.yml"
LOADED = time.time()  # app.py reloads this module when it or YML is newer (Streamlit Cloud keeps modules across deploys)
M = yaml.safe_load(YML.read_text(encoding="utf-8"))
SRC = {s["id"]: s for s in M["sources"]}
CITIES = {"auckland": "A", "christchurch": "C", "wellington": "W", "hamilton": "H"}
NAMES = {"auckland": "Auckland", "christchurch": "Christchurch", "wellington": "Wellington", "hamilton": "Hamilton"}
INK, MUTED, LINE, ACCENT, PANEL = "#18222f", "#5b6573", "#c9d3cf", "#176b5b", "#e5f1ed"


def text(x, y, s, size=13, weight="normal", fill=INK, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>'


def chips(x, y, cities):
    """A / C / W / H: filled when the city uses it."""
    out = []
    for i, (c, letter) in enumerate(CITIES.items()):
        on = c in cities
        out.append(f'<circle cx="{x + i * 20}" cy="{y - 4}" r="8" fill="{ACCENT if on else "white"}" stroke="{ACCENT if on else LINE}"/>'
                   + text(x + i * 20, y, letter, 10, "bold", "white" if on else LINE, "middle"))
    return "".join(out)


def arrow(x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" stroke-width="1.5" marker-end="url(#arrow)"/>'


def diagram():
    """Sources by group -> pipeline steps -> dashboard views, with A/C/W/H city chips."""
    W, top = 1120, 76
    body = [text(20, 28, "How the dashboard is built: sources → pipeline → views (all four cities)", 18, "bold"),
            text(20, 50, f"Generated from data/sources.yml · URLs checked {M['checked']} · "
                 "A = Auckland, C = Christchurch, W = Wellington, H = Hamilton (filled = used)", 12, fill=MUTED)]
    # Left: sources by group
    y, group_mid = top, []
    body.append(text(20, y, "SOURCES", 12, "bold", ACCENT))
    y += 12
    for g in M["groups"]:
        items = [s for s in M["sources"] if s["group"] == g]
        h = 30 + 22 * len(items)
        body.append(f'<rect x="20" y="{y}" width="400" height="{h}" rx="8" fill="{PANEL}" stroke="{LINE}"/>' + text(32, y + 20, g, 13, "bold"))
        for i, s in enumerate(items):
            ry = y + 42 + 22 * i
            body.append(text(32, ry, s["short"]) + chips(344, ry, s["used_in"]["cities"]))
        group_mid.append(y + h / 2)
        y += h + 10
    left_bottom = y
    # Middle: pipeline steps
    x0, w, y = 480, 290, top
    body.append(text(x0, y, "PIPELINE", 12, "bold", ACCENT))
    y += 12
    boxes = []
    for i, p in enumerate(M["pipeline"]):
        lines = textwrap.wrap(p["detail"], 44)
        h = 30 + 16 * len(lines)
        boxes.append((y, h))
        body.append(f'<rect x="{x0}" y="{y}" width="{w}" height="{h}" rx="8" fill="white" stroke="{ACCENT}"/>'
                    + text(x0 + 12, y + 20, f"{i + 1}. {p['step']}", 13, "bold")
                    + "".join(text(x0 + 12, y + 38 + 16 * j, line, 11.5, fill=MUTED) for j, line in enumerate(lines)))
        if i:
            body.append(arrow(x0 + w / 2, y - 18, x0 + w / 2, y - 2))
        y += h + 20
    mid_bottom = y
    for gy in group_mid:  # every group feeds Ingest
        body.append(arrow(420, gy, x0 - 4, boxes[0][0] + boxes[0][1] / 2))
    # Right: views
    x1, y = 830, top
    body.append(text(x1, y, "DASHBOARD VIEWS", 12, "bold", ACCENT))
    y += 12
    vtop = y
    for v in M["views"]:
        body.append(f'<rect x="{x1}" y="{y}" width="270" height="26" rx="6" fill="white" stroke="{LINE}"/>'
                    + text(x1 + 10, y + 18, v["name"]) + chips(x1 + 200, y + 18, v["cities"]))
        y += 32
    body.append(arrow(x0 + w, boxes[-1][0] + boxes[-1][1] / 2, x1 - 4, (vtop + y) / 2))
    return W, max(left_bottom, mid_bottom, y) + 10, "".join(body)


def timeline():
    """Each source's vintage, in date order (evenly spaced, not to scale)."""
    W, n = 1100, len(M["timeline"])
    body = [text(20, 24, "Data vintages, in date order (not to scale)", 15, "bold"),
            f'<line x1="60" y1="56" x2="{W - 60}" y2="56" stroke="{LINE}" stroke-width="3"/>']
    for i, t in enumerate(M["timeline"]):
        x = 60 + i * (W - 120) / (n - 1)
        anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
        body.append(f'<circle cx="{x}" cy="56" r="7" fill="{ACCENT}"/>' + text(x, 84, t["label"], 13, "bold", anchor=anchor)
                    + text(x, 102, t["when"], 12, fill=MUTED, anchor=anchor))
    return W, 114, "".join(body)


ALT = ("Diagram of how the dashboard is built. Sources, grouped as "
       + "; ".join(f"{g}: " + ", ".join(s["short"] for s in M["sources"] if s["group"] == g) for g in M["groups"])
       + ", feed a pipeline (" + " → ".join(p["step"] for p in M["pipeline"]) + ") that produces the dashboard views ("
       + ", ".join(v["name"] for v in M["views"]) + "). Timeline: "
       + ", ".join(f"{t['label']} {t['when']}" for t in M["timeline"]) + ".")

TIMELINE_ALT = ("Timeline of data vintages, in date order (not to scale): "
                + ", ".join(f"{t['label']} {t['when']}" for t in M["timeline"]) + ".")


def svg(*parts):
    """Stack (width, height, body) parts into one standalone SVG on a white background."""
    W, H = max(p[0] for p in parts), sum(p[1] for p in parts)
    out, y = [], 0
    for _, h, body in parts:
        out.append(f'<g transform="translate(0,{y})">{body}</g>')
        y += h
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'font-family="Helvetica, Arial, sans-serif"><title>{escape(ALT)}</title>'
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker></defs>'
            f'<rect width="{W}" height="{H}" fill="white"/>{"".join(out)}</svg>')


def cities(s):
    return ", ".join(NAMES[c] for c in s["used_in"]["cities"])


def link(s):
    return f"[{s['name']}]({s['url']})" if s["url"] else s["name"]


def readme_block():
    rows = [f"| {link(s)} | {s['used_for']} | {s['what_we_did']} | {s['date_range']} | {s['limitations']} | {cities(s)} |"
            for s in M["sources"]]
    return "\n".join([
        "<!-- sources:start (generated by `python sources.py` from data/sources.yml; do not edit by hand) -->",
        f'<img src="docs/data-sources.svg" alt="{escape(ALT)}" width="100%">', "",
        "| Source | Used for | What we did | Date range | Limitation | Cities |", "|---|---|---|---|---|---|", *rows, "",
        f"Full manifest (format, update frequency, geography, access dates, temporal mismatches, roadmap): "
        f"[`data/sources.yml`](data/sources.yml). Live page: [Data & Methods]({M['dashboard']}?city=auckland&view=methods).",
        "<!-- sources:end -->"])


def write():
    (ROOT / "docs" / "data-sources.svg").write_text(svg(diagram(), timeline()) + "\n", encoding="utf-8")
    readme = ROOT / "README.md"
    old = readme.read_text(encoding="utf-8")
    new = re.sub(r"<!-- sources:start.*?<!-- sources:end -->", lambda _: readme_block(), old, flags=re.S)
    assert new != old or readme_block() in old, "README has no <!-- sources:start --> ... <!-- sources:end --> block"
    readme.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    write()
    print("wrote docs/data-sources.svg and the README sources block")
