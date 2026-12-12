# SPDX-License-Identifier: Apache-2.0
"""README pictures: the terminal picture is generated from real output and carries no durations."""
import importlib.util
import re
import unittest
import xml.dom.minidom

from tests.helpers import ROOT

_spec = importlib.util.spec_from_file_location("term_svg", ROOT / "scripts" / "term-svg.py")
term_svg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(term_svg)


class TermSvg(unittest.TestCase):
    def test_durations_are_removed_and_test_lines_shortened(self):
        self.assertEqual(term_svg.shorten("Ran 7 tests in 0.123s"), "Ran 7 tests")
        line = "test_a_b (tests.test_x.Group.test_a_b) ... ok"
        self.assertEqual(term_svg.shorten(line), "Group.test_a_b ... ok")

    def test_text_is_escaped(self):
        svg = term_svg.render(["$ echo '<a & b>'", "<a & b>"])
        xml.dom.minidom.parseString(svg)
        self.assertIn("&lt;a &amp; b&gt;", svg)

    def test_readme_pictures_are_valid_svg_without_durations(self):
        for name in ("logo.svg", "architecture.svg", "host-tests.svg", "crashcut.svg"):
            text = (ROOT / "docs" / "media" / name).read_text(encoding="utf-8")
            xml.dom.minidom.parseString(text)
            self.assertIsNone(re.search(r"\d+(\.\d+)? ?(s|ms)\b", text.split(">", 1)[1]), name)


if __name__ == "__main__":
    unittest.main()
