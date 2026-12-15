#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render the 3:2 image gallery for the submission form from committed files.

Every line on a terminal card is a line of a committed result file in results/,
picked by the ordered patterns in docs/gallery/devpost/gallery.json; a gap
between picked lines is shown as one "…" line. A figure card shows a committed
SVG or PNG from docs/media/ (a PNG may be cropped with "view").
  python3 scripts/gallery.py                  write the PNGs, cards.json, README.md
  python3 scripts/gallery.py --html-only DIR  write one HTML page per card (no browser)
  python3 scripts/gallery.py --check          exit 1 if the committed set is stale
Rendering needs Playwright with Chromium; the other modes use the stdlib only.
"""
import base64
import hashlib
import html
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "docs" / "gallery" / "devpost" / "gallery.json"
FONTS = ROOT / "video" / "fonts"
GAP = "…"
TIMING = re.compile(r"[0-9] ?(ms|µs|us|ns)\b|[0-9]+(\.[0-9]+)? ?(seconds|secs)\b")
NUMBER = re.compile(r"(?<![\w.])(0x[0-9a-fA-F]+|\d+(?:\.\d+)?)(?![\w])")
# Palette of the README terminal pictures (scripts/term-svg.py), plus the panel edge and caption grey.
BG, BAR, FG, DIM, OK, PROMPT = "#0f1c17", "#1b2e26", "#e6e2d8", "#8fa39a", "#7fd1a8", "#e8a23a"
INK, EDGE = "#0a1511", "#2a4237"
OUTCOME = re.compile(r"\b(COMMITTED|ACCEPTED|REJECTED|ROLLED-BACK)\b")
MIME = {".svg": "image/svg+xml", ".png": "image/png"}


class GalleryError(Exception):
    pass


def load(path=CONFIG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pick(text, patterns, after=None):
    """Lines of text matched by patterns in order, each after the previous
    match; a skipped stretch between two picks becomes one GAP line."""
    lines = [line.rstrip() for line in text.splitlines()]
    i = 0
    if after:
        rx = re.compile(after)
        i = next((n for n, line in enumerate(lines) if rx.search(line)), None)
        if i is None:
            raise GalleryError(f"'after' pattern {after!r} has no match")
    out, last = [], None
    for pat in patterns:
        rx = re.compile(pat)
        n = next((n for n in range(i, len(lines)) if rx.search(lines[n])), None)
        if n is None:
            raise GalleryError(f"pick pattern {pat!r} has no match after line {i + 1}")
        if last is not None and n != last + 1:
            out.append(GAP)
        out.append(lines[n])
        last, i = n, n + 1
    return out


def numbers(text):
    return {m.group(1).lower() for m in NUMBER.finditer(text)}


def card_lines(card):
    """Terminal lines of a card ([] for a figure)."""
    if card["kind"] != "terminal":
        return []
    return pick((ROOT / card["log"]).read_text(encoding="utf-8"), card["pick"], card.get("after"))


def number_source(card):
    """The committed text a caption's numbers must come from: the log, the SVG, or 'numbers_from'."""
    path = card.get("numbers_from") or (card["log"] if card["kind"] == "terminal" else card["figure"])
    if Path(path).suffix == ".png":
        raise GalleryError(f"{card['id']}: a PNG figure needs 'numbers_from' (a text file)")
    return (ROOT / path).read_text(encoding="utf-8")


def validate(cfg):
    """Raise GalleryError naming the card when a rule of the form or the repo is broken."""
    cards = cfg["cards"]
    if not 6 <= len(cards) <= 8:
        raise GalleryError(f"{len(cards)} cards; the set is 6 to 8")
    if cfg["term_px"] < 22 or any(c.get("term_px", 22) < 22 for c in cards):
        raise GalleryError("terminal text under 22 px does not read on the form")
    for card in cards:
        cid, cap = card["id"], card["caption"]
        if len(cap) > cfg["caption_max"]:
            raise GalleryError(f"{cid}: caption is {len(cap)} characters (max {cfg['caption_max']})")
        if card["kind"] == "figure" and (not card["figure"].startswith("docs/media/")
                                         or Path(card["figure"]).suffix not in MIME):
            raise GalleryError(f"{cid}: a figure is an SVG or PNG in docs/media/")
        lines = card_lines(card)
        for text in [card["title"], cap] + lines:
            if TIMING.search(text):
                raise GalleryError(f"{cid}: timing figure in {text!r}")
        missing = numbers(cap) - numbers(number_source(card))
        if missing:
            raise GalleryError(f"{cid}: caption numbers not in the source: {sorted(missing)}")


def font_face(family, name):
    data = base64.b64encode((FONTS / name).read_bytes()).decode()
    return (f"@font-face{{font-family:'{family}';font-weight:100 900;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")


def data_url(path):
    return f"data:{MIME[Path(path).suffix]};base64," + base64.b64encode((ROOT / path).read_bytes()).decode()


def line_colour(line):
    if line.startswith("$ ") or line.startswith("#"):
        return PROMPT
    if re.match(r"^\|[-|: ]+\|$", line):
        return DIM
    return FG


def term_line(line):
    if line == GAP:
        return f'<div class="l gap">{GAP}</div>'
    text = html.escape(line)
    text = OUTCOME.sub(lambda m: f'<b class="{"ok" if m.group(1) in ("COMMITTED", "ACCEPTED") else "no"}">'
                                 f"{m.group(1)}</b>", text)
    text = re.sub(r"\bpass\b(?= \|$)", '<b class="ok">pass</b>', text)
    return f'<div class="l" style="color:{line_colour(line)}">{text or "&nbsp;"}</div>'


CSS = """
*{box-sizing:border-box;margin:0}
html,body{width:%(w)dpx;height:%(h)dpx;overflow:hidden;background:%(ink)s}
body{display:flex;flex-direction:column;padding:54px 64px 58px;font-family:'Geist';color:%(fg)s}
h1{font-weight:640;font-size:%(h1)dpx;line-height:1.2;letter-spacing:-.022em}
p.cap{margin-top:16px;max-width:1220px;font-weight:420;font-size:28px;line-height:1.36;color:%(dim)s}
.panel{margin-top:32px;flex:1;min-height:0;display:flex;flex-direction:column;background:%(bg)s;
  border:1px solid %(edge)s;border-radius:12px;overflow:hidden}
.bar{display:flex;align-items:center;gap:16px;padding:11px 24px;background:%(bar)s;
  font:400 19px 'Geist Mono';color:%(dim)s}
.dots{display:flex;gap:8px}.dots i{width:12px;height:12px;border-radius:50%%;background:%(edge)s}
.brand{margin-left:auto;display:flex;align-items:center;gap:12px;font:560 20px 'Geist';color:%(fg)s}
.brand img{width:30px;height:30px;border-radius:7px}
.body{flex:1;min-height:0;overflow:hidden;padding:%(pad)dpx 34px}
.term{font:400 %(px)dpx/1.44 'Geist Mono';white-space:pre}
.term b{font-weight:600}.term b.ok{color:%(ok)s}.term b.no{color:%(prompt)s}
.gap{color:%(dim)s;line-height:.9;letter-spacing:.1em}
.fig{display:flex;align-items:center;justify-content:center;padding:18px;background:%(figbg)s}
.fig img{width:100%%;height:100%%;object-fit:contain%(view)s}
"""


def page(cfg, card):
    """One self-contained HTML page for a card (fonts and images as data URLs)."""
    w, h = cfg["size"]
    view = card.get("view")
    css = CSS % {
        "w": w, "h": h, "ink": INK, "fg": FG, "dim": DIM, "ok": OK, "prompt": PROMPT, "bg": BG, "bar": BAR,
        "edge": EDGE, "h1": card.get("title_px", 58), "px": card.get("term_px", cfg["term_px"]),
        "pad": card.get("pad_px", 24), "figbg": card.get("figure_bg", BG),
        "view": f";object-view-box:inset({' '.join(f'{v}px' for v in view)})" if view else "",
    }
    fonts = font_face("Geist", "geist-latin.woff2") + font_face("Geist Mono", "geist-mono-latin.woff2")
    if card["kind"] == "terminal":
        inner = '<div class="body" data-fit><div class="term">' + "".join(
            term_line(line) for line in card_lines(card)) + "</div></div>"
        label = card["log"]
    else:
        inner = f'<div class="body fig" data-fit><img alt="" src="{data_url(card["figure"])}"></div>'
        label = card["figure"]
    return "".join([
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        f"<title>{html.escape(card['title'])}</title><style>{fonts}{css}</style></head><body>",
        f'<h1>{html.escape(card["title"])}</h1>',
        f'<p class="cap">{html.escape(card["caption"])}</p>',
        f'<div class="panel"><div class="bar"><span class="dots"><i></i><i></i><i></i></span>{html.escape(label)}'
        f'<span class="brand"><img alt="" src="{data_url(cfg["logo"])}">{html.escape(cfg["name"])}</span></div>'
        f"{inner}</div>",
        "</body></html>\n",
    ])


def pages(cfg):
    validate(cfg)
    return {card["id"]: page(cfg, card) for card in cfg["cards"]}


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise GalleryError("not a PNG")
    return struct.unpack(">II", data[16:24])


def readme(cfg):
    out = ["# Image gallery for the submission form", "",
           f"{len(cfg['cards'])} images at {cfg['size'][0]} x {cfg['size'][1]} (3:2), in upload order. "
           "The first one is also the thumbnail. Every terminal line in them is a line of a committed result "
           "file in `results/`; the figures are the committed pictures in `docs/media/`. "
           "`python3 scripts/gallery.py` renders them from `gallery.json`.", ""]
    for n, card in enumerate(cfg["cards"], 1):
        src = card["log"] if card["kind"] == "terminal" else card["figure"]
        out += [f"## {n}. {card['title']}", "", f"![{card['title']}]({card['id']}.png)", "",
                card["caption"], "", f"Source: `{src}`", ""]
    return "\n".join(out)


def render(cfg, html_pages, out):
    """Screenshot every page with Chromium; fail on overflow, size or file size."""
    from playwright.sync_api import sync_playwright
    w, h = cfg["size"]
    record, errors = {}, []
    overflow_js = """() => [...document.querySelectorAll('[data-fit], .term')]
        .filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
        .map(e => `${e.className || e.tagName} ${e.scrollWidth}x${e.scrollHeight} in ${e.clientWidth}x${e.clientHeight}`)"""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        for cid, doc in html_pages.items():
            pg.set_content(doc, wait_until="load")
            pg.evaluate("document.fonts.ready")
            bad = pg.evaluate(overflow_js)
            if bad:
                errors.append(f"{cid}: content overflows {bad}")
                continue
            png = pg.screenshot(type="png", clip={"x": 0, "y": 0, "width": w, "height": h})
            if png_size(png) != (w, h) or len(png) > cfg["file_max"]:
                raise GalleryError(f"{cid}: PNG is {png_size(png)} and {len(png)} bytes")
            (out / f"{cid}.png").write_bytes(png)
            record[cid] = {"html": sha(doc), "png": sha(png)}
            print(f"gallery: {out.relative_to(ROOT)}/{cid}.png")
        browser.close()
    if errors:
        raise GalleryError("; ".join(errors))
    return record


def check(cfg, html_pages, out):
    """Problems with the committed set: stale HTML hash, missing or changed PNG, extra PNG."""
    rec_path = out / "cards.json"
    rec = json.loads(rec_path.read_text()) if rec_path.exists() else {}
    problems = []
    for cid, doc in html_pages.items():
        png = out / f"{cid}.png"
        if rec.get(cid, {}).get("html") != sha(doc):
            problems.append(f"{cid}: page changed since the PNG was rendered")
        elif not png.exists() or rec[cid].get("png") != sha(png.read_bytes()):
            problems.append(f"{cid}: PNG missing or not the recorded render")
    extra = {p.stem for p in out.glob("*.png")} - set(html_pages)
    problems += [f"{x}.png is not a card" for x in sorted(extra)]
    if set(rec) != set(html_pages):
        problems.append("cards.json lists other cards than gallery.json")
    if not (out / "README.md").exists() or (out / "README.md").read_text() != readme(cfg):
        problems.append("README.md is stale")
    return problems


def main(argv):
    cfg = load()
    out = ROOT / cfg["out"]
    try:
        html_pages = pages(cfg)
        if "--html-only" in argv:
            target = Path(argv[argv.index("--html-only") + 1])
            target.mkdir(parents=True, exist_ok=True)
            for cid, doc in html_pages.items():
                (target / f"{cid}.html").write_text(doc, encoding="utf-8")
            return 0
        if "--check" in argv:
            problems = check(cfg, html_pages, out)
            for msg in problems:
                print(f"gallery: {msg}; run python3 scripts/gallery.py", file=sys.stderr)
            return 1 if problems else 0
        record = render(cfg, html_pages, out)
    except GalleryError as e:
        print(f"gallery: {e}", file=sys.stderr)
        return 1
    for stale in set(p.stem for p in out.glob("*.png")) - set(record):
        (out / f"{stale}.png").unlink()
    (out / "cards.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    (out / "README.md").write_text(readme(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
