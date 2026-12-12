# SPDX-License-Identifier: Apache-2.0
"""README pictures: the terminal picture is generated from real output and carries no durations."""
import importlib.util
import os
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

    def test_window_title_is_escaped_and_defaults_to_host_build(self):
        self.assertIn("twinslot-qnx · host build<", term_svg.render(["x"]))
        svg = term_svg.render(["x"], "QNX <target>")
        xml.dom.minidom.parseString(svg)
        self.assertIn("twinslot-qnx · QNX &lt;target&gt;<", svg)

    def test_qnx_picture_shows_the_committed_target_verdict(self):
        text = (ROOT / "docs" / "media" / "qnx-runs.svg").read_text(encoding="utf-8")
        report = (ROOT / "results" / "qnx" / "RUN.md").read_text(encoding="utf-8")
        count = re.search(r"\*\*(\d+/\d+)\*\*", report).group(1)
        self.assertIn(f"{count} runs matched their scenario", text)
        self.assertIn("QNX qnx-target 8.0.0", text)

    def test_readme_test_count_is_the_suite_count(self):
        # The README states the size of the host suite in several places, and the terminal picture shows it;
        # each one must be the number of tests unittest discovers now, so a new test cannot leave them stale.
        count = unittest.TestLoader().discover(str(ROOT / "tests"), top_level_dir=str(ROOT)).countTestCases()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        stated = re.findall(r"(\d+) (?:host tests pass|tests OK|tests in|ujian lulus)", readme)
        stated += re.findall(r"The host suite has (\d+) tests", readme)
        self.assertGreaterEqual(len(stated), 5)
        self.assertEqual(set(stated), {str(count)})
        if os.environ.get("TS_TERM_SVG"):
            return  # scripts/term-svg.py is drawing this picture from this very run
        picture = (ROOT / "docs" / "media" / "host-tests.svg").read_text(encoding="utf-8")
        self.assertIn(f"Ran {count} tests", picture)

    def test_readme_pictures_are_valid_svg_without_durations(self):
        for name in ("logo.svg", "architecture.svg", "host-tests.svg", "crashcut.svg", "qnx-runs.svg"):
            text = (ROOT / "docs" / "media" / name).read_text(encoding="utf-8")
            xml.dom.minidom.parseString(text)
            self.assertIsNone(re.search(r"\d+(\.\d+)? ?(s|ms)\b", text.split(">", 1)[1]), name)


if __name__ == "__main__":
    unittest.main()
