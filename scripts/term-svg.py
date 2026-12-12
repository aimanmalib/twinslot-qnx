#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run real commands and draw their output as a terminal picture (SVG) for the README.

Usage: python3 scripts/term-svg.py [--title TEXT] OUT.svg 'cmd one' 'cmd two' ...

TEXT is the window title after "twinslot-qnx · " (default: host build).

Each command runs from the repo root; its prompt line and its output are drawn as text.
Durations are removed (the README carries no timing numbers), unittest lines are
shortened to "Class.test ... ok", and the picture is regenerated, never hand-edited.
"""
import os
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
FONT = 13
LINE = 18
PAD = 16
CHAR_W = 7.8
MAX_COLS = 96

# Colours of the picture (one place; the README image only).
BG, BAR, FG, DIM, OK, PROMPT = "#0f1c17", "#1b2e26", "#e6e2d8", "#8fa39a", "#7fd1a8", "#e8a23a"

_UNITTEST = re.compile(r"^(test_\w+) \(tests\.\w+\.(\w+)\.test_\w+\) \.\.\. (\w+)$")
_TIMING = re.compile(r" in \d+(\.\d+)?s$")


def shorten(line):
    m = _UNITTEST.match(line)
    if m:
        line = f"{m.group(2)}.{m.group(1)} ... {m.group(3)}"
    line = _TIMING.sub("", line)
    if set(line) == {"-"}:
        line = "-" * 60
    return line[:MAX_COLS]


def run(cmd):
    # TS_TERM_SVG tells the suite it is being drawn: the picture it would check is the one being written.
    env = dict(os.environ, TS_TERM_SVG="1")
    p = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, env=env)
    out = (p.stdout + p.stderr).splitlines()
    if p.returncode != 0:
        sys.exit(f"term-svg: '{cmd}' exited {p.returncode}; picture not written")
    return [shorten(l) for l in out]


def colour(line):
    if line.startswith("$ "):
        return PROMPT
    if line.endswith("... ok") or line == "OK" or line.startswith("pass "):
        return OK
    if line.startswith("Ran ") or set(line) == {"-"}:
        return DIM
    return FG


def render(lines, title="host build"):
    width = int(PAD * 2 + CHAR_W * max(len(l) for l in lines))
    height = PAD * 2 + 28 + LINE * len(lines)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Terminal: twinslot {escape(title)}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{BG}"/>',
        f'<rect width="{width}" height="28" rx="10" fill="{BAR}"/>',
        f'<rect y="18" width="{width}" height="10" fill="{BAR}"/>',
    ]
    for i, c in enumerate(("#e5655c", "#e8a23a", "#5fbf7f")):
        parts.append(f'<circle cx="{PAD + i * 18}" cy="14" r="5" fill="{c}"/>')
    parts.append(f'<text x="{width / 2}" y="18" fill="{DIM}" font-family="ui-monospace, Menlo, Consolas, monospace" '
                 f'font-size="12" text-anchor="middle">twinslot-qnx · {escape(title)}</text>')
    parts.append(f'<g font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="{FONT}" xml:space="preserve">')
    for i, line in enumerate(lines):
        y = 28 + PAD + LINE * i + FONT
        parts.append(f'<text x="{PAD}" y="{y}" fill="{colour(line)}">{escape(line)}</text>')
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


def main(argv):
    title = "host build"
    if len(argv) > 2 and argv[1] == "--title":
        title, argv = argv[2], argv[:1] + argv[3:]
    if len(argv) < 3:
        sys.exit(__doc__)
    lines = []
    for cmd in argv[2:]:
        lines.append(f"$ {cmd}")
        lines.extend(run(cmd))
    Path(argv[1]).write_text(render(lines, title), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
