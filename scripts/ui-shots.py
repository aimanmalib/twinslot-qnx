#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Drive the update replay dashboard (ui/) in real browsers and take its screenshots.

    python3 scripts/ui-shots.py [--out docs/media]

Needs Python Playwright with Chromium and WebKit installed (a developer tool; the
host tests do not run it). It serves the repository on 127.0.0.1, then for a desktop
Chromium window, an iPhone 13 WebKit page and a 320 px WebKit page it clicks through
the replay: trial switch, a crash point, play and pause, the language switch and the
QNX run. It fails when a step finds no expected text, when the page is wider than
the screen, or when the browser logs an error. Screenshots go to --out.
"""
import argparse
import functools
import http.server
import json
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def overflow(page):
    return page.evaluate("""() => {
        const d = document.documentElement;
        const wide = [...document.querySelectorAll('body *')].filter(e => {
            const r = e.getBoundingClientRect();
            return r.width > 0 && r.right > d.clientWidth + 1 && !e.closest('.table-wrap');
        }).map(e => e.tagName.toLowerCase() + '.' + e.className).slice(0, 5);
        return {scroll: d.scrollWidth, client: d.clientWidth, wide};
    }""")


def walk(page, base, name, shots, out, steps):
    errors = []
    # A run whose files are not committed yet (results/qnx/) answers 404 by design.
    page.on("console", lambda m: errors.append(m.text)
            if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
    page.on("response", lambda r: errors.append("%d %s" % (r.status, r.url))
            if r.status >= 400 and "/results/qnx/" not in r.url else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/ui/?k=6")
    page.wait_for_selector(".tick[aria-current=step]")

    def check(label, ok, detail=""):
        steps.append({"browser": name, "step": label, "ok": bool(ok), "detail": detail})

    check("load: 42 crash points line", "42 of 42" in page.inner_text("#cut-total"))
    check("load: 7 of 7 verdicts", "7 of 7" in page.inner_text("#attacks-total"))
    check("load: attacker 0 accepted", "0 accepted" in page.inner_text("#attacker-total"))
    check("load: disclaimer", "Educational prototype" in page.inner_text(".disclaimer"))
    check("k=6: slot B half way", page.locator("#slots-before .slot").count() == 2)
    if "desktop" in shots:
        page.screenshot(path=str(out / shots["desktop"]), full_page=True)

    page.click("[data-trial=fail]")
    page.click(".tick[data-k='19']")
    check("click fail trial + point 19: rolled back", "version 1" in page.inner_text("#verdict"),
          page.inner_text("#verdict"))
    check("point 19 names the step", "trial" in page.inner_text("#step-name"))

    page.click("#play")
    page.wait_for_function("document.querySelector('#k-out').textContent.startsWith('21')", timeout=10000)
    check("play reaches the last point", page.get_attribute("#play", "aria-pressed") == "false")
    page.click("#prev")
    check("prev steps back", page.inner_text("#k-out").startswith("20"))

    page.click("[data-lang=ms]")
    check("language BM", "Pulih" in page.inner_text("#verdict") and page.get_attribute("html", "lang") == "ms")
    o = overflow(page)
    check("BM: no horizontal overflow", o["scroll"] <= o["client"] and not o["wide"], json.dumps(o))
    page.click("[data-lang=en]")

    page.click("[data-src=qnx]")
    page.wait_for_selector("#cut-missing:not([hidden])")
    check("QNX run without files: empty state", "results/qnx/crashcut.jsonl" in page.inner_text("#cut-missing"))
    page.click("[data-src=host]")
    page.wait_for_selector("#cut-body:not([hidden])")

    page.goto(base + "/ui/?k=4")
    page.wait_for_selector(".tick[aria-current=step]")
    o = overflow(page)
    check("EN: no horizontal overflow", o["scroll"] <= o["client"] and not o["wide"], json.dumps(o))
    if "page" in shots:
        page.locator("#cut").scroll_into_view_if_needed()
        page.evaluate("window.scrollTo(0, document.querySelector('#cut').offsetTop - 12)")
        page.screenshot(path=str(out / shots["page"]), scale="css")
    check("no browser errors", not errors, "; ".join(errors[:3]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "media"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    steps = []
    with sync_playwright() as p:
        chromium = p.chromium.launch()
        ctx = chromium.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        walk(ctx.new_page(), base, "chromium-desktop", {"desktop": "dashboard.png"}, out, steps)
        chromium.close()
        webkit = p.webkit.launch()
        ctx = webkit.new_context(**p.devices["iPhone 13"])
        walk(ctx.new_page(), base, "webkit-iphone13", {"page": "dashboard-iphone.png"}, out, steps)
        ctx = webkit.new_context(viewport={"width": 320, "height": 640}, is_mobile=True, has_touch=True)
        walk(ctx.new_page(), base, "webkit-320", {}, out, steps)
        webkit.close()
    httpd.shutdown()
    failed = [s for s in steps if not s["ok"]]
    for s in steps:
        print(("ok   " if s["ok"] else "FAIL ") + s["browser"] + ": " + s["step"] + (("  " + s["detail"]) if not s["ok"] else ""))
    print("%d/%d steps ok" % (len(steps) - len(failed), len(steps)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
