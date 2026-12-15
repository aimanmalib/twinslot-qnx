# SPDX-License-Identifier: Apache-2.0
"""The 3:2 gallery for the submission form (docs/gallery/devpost/): every terminal line on a card is a
line of the committed result file it names, captions fit the form and only state numbers the source has,
no timing figures, the PNGs on disk are exactly the cards at 1500 x 1000 and at most 5 MB, and the
committed set is not stale. Runs without a browser (scripts/gallery.py --html-only and --check)."""
import html
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAL = ROOT / "docs" / "gallery" / "devpost"
SCRIPT = ROOT / "scripts" / "gallery.py"
TIMING = re.compile(r"[0-9] ?(ms|µs|us|ns)\b|[0-9]+(\.[0-9]+)? ?(seconds|secs)\b")
NUMBER = re.compile(r"(?<![\w.])(0x[0-9a-fA-F]+|\d+(?:\.\d+)?)(?![\w])")
LINE = re.compile(r'<div class="l"[^>]*>(.*?)</div>')
GAP = "…"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=ROOT)


class Gallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))
        cls.cards = cls.cfg["cards"]
        cls.tmp = tempfile.TemporaryDirectory()
        res = run("--html-only", cls.tmp.name)
        if res.returncode != 0:
            raise AssertionError(res.stderr)
        cls.pages = {c["id"]: (Path(cls.tmp.name) / f"{c['id']}.html").read_text(encoding="utf-8")
                     for c in cls.cards}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def card_lines(self, cid):
        return [html.unescape(re.sub(r"<[^>]+>", "", m)) for m in LINE.findall(self.pages[cid])]

    def test_six_to_eight_cards_3_by_2(self):
        self.assertTrue(6 <= len(self.cards) <= 8)
        self.assertGreaterEqual(self.cfg["term_px"], 22)
        for card in self.cards:
            self.assertGreaterEqual(card.get("term_px", 22), 22, card["id"])
        self.assertEqual(self.cfg["size"], [1500, 1000])
        self.assertLessEqual(self.cfg["caption_max"], 119)

    def test_terminal_lines_are_lines_of_the_committed_log(self):
        for card in self.cards:
            if card["kind"] != "terminal":
                continue
            source = [line.rstrip() for line in (ROOT / card["log"]).read_text(encoding="utf-8").splitlines()]
            lines = [x for x in self.card_lines(card["id"]) if x != GAP]
            self.assertGreaterEqual(len(lines), 5, card["id"])
            for line in lines:
                self.assertIn(line.replace(" ", ""), source, card["id"])
            self.assertIn(card["log"], self.pages[card["id"]])

    def test_figure_cards_embed_a_committed_picture(self):
        figures = [c for c in self.cards if c["kind"] == "figure"]
        self.assertTrue(figures)
        for card in figures:
            self.assertTrue(card["figure"].startswith("docs/media/"), card["id"])
            self.assertIn(Path(card["figure"]).suffix, (".svg", ".png"), card["id"])
            self.assertTrue((ROOT / card["figure"]).is_file())
            if card["figure"].endswith(".png"):
                self.assertTrue((ROOT / card["numbers_from"]).is_file(), card["id"])

    def test_captions_fit_and_name_only_numbers_from_the_source(self):
        for card in self.cards:
            cap = card["caption"]
            self.assertTrue(0 < len(cap) <= self.cfg["caption_max"], (card["id"], len(cap)))
            src = (ROOT / (card.get("numbers_from") or card.get("log") or card["figure"])).read_text(encoding="utf-8")
            have = {m.group(1).lower() for m in NUMBER.finditer(src)}
            for m in NUMBER.finditer(cap):
                self.assertIn(m.group(1).lower(), have, card["id"])

    def test_no_timing_figures(self):
        for card in self.cards:
            for text in [card["title"], card["caption"]] + self.card_lines(card["id"]):
                self.assertIsNone(TIMING.search(text), (card["id"], text))
        self.assertIsNone(TIMING.search((GAL / "README.md").read_text(encoding="utf-8")))

    def test_pages_are_self_contained(self):
        for cid, page in self.pages.items():
            self.assertNotRegex(page, r"(src|href)=\"(https?:)?//", cid)
            self.assertNotIn("url(http", page, cid)

    def test_pngs_are_the_cards_at_1500_by_1000(self):
        on_disk = sorted(p.name for p in GAL.glob("*.png"))
        self.assertEqual(on_disk, sorted(c["id"] + ".png" for c in self.cards))
        for name in on_disk:
            data = (GAL / name).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", name)
            self.assertEqual(struct.unpack(">II", data[16:24]), (1500, 1000), name)
            self.assertLessEqual(len(data), 5 * 1024 * 1024, name)

    def test_readme_lists_cards_in_order(self):
        text = (GAL / "README.md").read_text(encoding="utf-8")
        pos = [text.index(f"({c['id']}.png)") for c in self.cards]
        self.assertEqual(pos, sorted(pos))
        for card in self.cards:
            self.assertIn(card["caption"], text)

    def test_committed_set_is_not_stale(self):
        res = run("--check")
        self.assertEqual(res.returncode, 0, res.stderr)


class Picking(unittest.TestCase):
    """The picking rules themselves, on a small fixture."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import gallery
        self.g = gallery
        self.text = "## 1. a\none\ntwo\nthree\n## 2. b\nfour\n"

    def test_gap_between_picks(self):
        self.assertEqual(self.g.pick(self.text, ["^one", "^three"]), ["one", GAP, "three"])
        self.assertEqual(self.g.pick(self.text, ["^one", "^two"]), ["one", "two"])

    def test_after_and_order(self):
        self.assertEqual(self.g.pick(self.text, ["^##"], after="^## 2"), ["## 2. b"])
        with self.assertRaises(self.g.GalleryError):
            self.g.pick(self.text, ["^three", "^one"])

    def test_missing_pattern_fails(self):
        with self.assertRaises(self.g.GalleryError):
            self.g.pick(self.text, ["^five"])

    def test_long_caption_and_timing_fail(self):
        cfg = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))
        cfg["cards"][0]["caption"] = "x" * (cfg["caption_max"] + 1)
        with self.assertRaises(self.g.GalleryError):
            self.g.validate(cfg)
        cfg = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))
        cfg["cards"][0]["caption"] = "10 runs in 10 ms"
        with self.assertRaises(self.g.GalleryError):
            self.g.validate(cfg)

    def test_caption_number_not_in_source_fails(self):
        cfg = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))
        cfg["cards"][0]["caption"] = "11 of 11 runs match"
        with self.assertRaises(self.g.GalleryError):
            self.g.validate(cfg)

    def test_png_figure_needs_numbers_from(self):
        cfg = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))
        card = next(c for c in cfg["cards"] if c.get("figure", "").endswith(".png"))
        del card["numbers_from"]
        with self.assertRaises(self.g.GalleryError):
            self.g.validate(cfg)


def load_tests(loader, tests, pattern):
    """Left out of `unittest discover`: README.md and docs/media/host-tests.svg state the size of the
    discovered host suite, and the picture is a committed README asset. The gallery checks run as their
    own step: `python3 -m unittest tests.test_gallery tests.test_borang` (make check, scripts/gerbang-ujian.sh)."""
    return unittest.TestSuite() if pattern is not None else tests


if __name__ == "__main__":
    unittest.main()
