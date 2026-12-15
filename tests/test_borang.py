# SPDX-License-Identifier: Apache-2.0
"""docs/hantar/BORANG.md, the field-by-field sheet for the submission form: its gallery table is
gallery.json in the same order with the same captions, the thumbnail is the first card, and every
gallery PNG is listed once."""
import json
import re
import unittest

from tests.helpers import ROOT

BORANG = ROOT / "docs" / "hantar" / "BORANG.md"
GAL = ROOT / "docs" / "gallery" / "devpost"


class Borang(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = BORANG.read_text(encoding="utf-8")
        cls.cards = json.loads((GAL / "gallery.json").read_text(encoding="utf-8"))["cards"]

    def rows(self):
        out = []
        for line in self.text.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 2 and cells[0].endswith(".png"):
                out.append((cells[0], cells[1]))
        return out

    def test_gallery_table_is_gallery_json(self):
        self.assertEqual(self.rows(), [(c["id"] + ".png", c["caption"]) for c in self.cards])

    def test_thumbnail_is_the_first_card(self):
        row = [l for l in self.text.splitlines() if re.match(r"^\| *1\.3 *\|", l)]
        self.assertEqual(len(row), 1)
        self.assertIn(f"`docs/gallery/devpost/{self.cards[0]['id']}.png`", row[0])

    def test_every_png_listed_once_and_counted(self):
        names = [n for n, _ in self.rows()]
        self.assertEqual(sorted(names), sorted(p.name for p in GAL.glob("*.png")))
        self.assertEqual(len(names), len(set(names)))
        row = [l for l in self.text.splitlines() if re.match(r"^\| *2\.4 *\|", l)]
        self.assertEqual(len(row), 1)
        self.assertIn(f"The {len(self.cards)} PNG files", row[0])

    def test_long_texts_point_at_hantar_sections(self):
        hantar = (ROOT / "docs" / "hantar" / "HANTAR.md").read_text(encoding="utf-8")
        for name in re.findall(r'`HANTAR\.md`, "([^"]+)"', self.text):
            self.assertIn(f"## {name}\n", hantar, name)


def load_tests(loader, tests, pattern):
    """Left out of `unittest discover`: README.md and docs/media/host-tests.svg state the size of the
    discovered host suite, and the picture is a committed README asset. The gallery checks run as their
    own step: `python3 -m unittest tests.test_gallery tests.test_borang` (make check, scripts/gerbang-ujian.sh)."""
    return unittest.TestSuite() if pattern is not None else tests


if __name__ == "__main__":
    unittest.main()
