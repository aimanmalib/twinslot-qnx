# SPDX-License-Identifier: Apache-2.0
"""Write the demo video's captions as a SubRip file from the generated video/index.html.

    python3 video/srt.py [video/index.html] [video/demo.srt]

The groups and times are the ones burnt into the video, so the .srt can be
uploaded next to it.
"""
import html
import re
import sys

CAPTION = re.compile(r'<div id="cap-[^"]+" class="clip cap" data-start="([0-9.]+)" '
                     r'data-duration="([0-9.]+)"[^>]*><span>(.*?)</span></div>')


def clock(sec):
    ms = int(round(sec * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def captions(page):
    """[(start, end, text)] in time order."""
    return sorted((float(a), float(a) + float(d), html.unescape(t)) for a, d, t in CAPTION.findall(page))


def srt(caps):
    return "".join("%d\n%s --> %s\n%s\n\n" % (n, clock(a), clock(b), t) for n, (a, b, t) in enumerate(caps, 1))


def main(argv):
    src = argv[1] if len(argv) > 1 else "video/index.html"
    dst = argv[2] if len(argv) > 2 else "video/demo.srt"
    with open(src, encoding="utf-8") as f:
        caps = captions(f.read())
    if not caps:
        sys.exit("srt.py: no captions in %s" % src)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(srt(caps))
    print("srt.py: %d captions -> %s" % (len(caps), dst))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
