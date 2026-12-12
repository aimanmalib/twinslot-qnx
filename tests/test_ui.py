# SPDX-License-Identifier: Apache-2.0
"""The update replay dashboard (ui/): texts in both languages, the files it replays,
no network loads, and pinned fonts. The browser walk itself is scripts/ui-shots.py."""
import hashlib
import json
import pathlib
import re
import unittest

from tests.helpers import ROOT

UI = ROOT / "ui"
STRINGS = json.loads((UI / "strings.json").read_text())
SOURCES = json.loads((UI / "sources.json").read_text())
HTML = (UI / "index.html").read_text()
APP = (UI / "app.js").read_text()
CSS = (UI / "style.css").read_text()


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class Texts(unittest.TestCase):
    def test_english_and_malay_have_the_same_keys(self):
        self.assertEqual(sorted(STRINGS), ["en", "ms"])
        self.assertEqual(sorted(STRINGS["en"]), sorted(STRINGS["ms"]))
        for lang, table in STRINGS.items():
            self.assertEqual([k for k, v in table.items() if not v.strip()], [], lang)

    def test_every_key_the_page_uses_exists(self):
        used = set(re.findall(r'data-i18n(?:-label)?="([\w-]+)"', HTML))
        used |= {k for k in re.findall(r'\bt\("([\w-]+)"', APP) if not k.endswith("_")}  # "r_" + reason: below
        used |= {s["label"] for s in SOURCES["sources"]}
        self.assertEqual(sorted(used - set(STRINGS["en"])), [])

    def test_disclaimer_is_on_the_page_in_both_languages(self):
        self.assertIn('data-i18n="disclaimer"', HTML)
        self.assertIn("Educational prototype, not production automotive software", STRINGS["en"]["disclaimer"])
        self.assertIn("Prototaip pendidikan, bukan perisian kereta pengeluaran", STRINGS["ms"]["disclaimer"])

    def test_every_scenario_and_reason_in_the_results_has_a_label(self):
        scenarios = {d.name for d in (ROOT / "scenarios" / "attacks").iterdir() if d.is_dir()}
        reasons = set(json.loads((ROOT / "results" / "attacker" / "report.json").read_text())["by_reason"])
        reasons |= {r["reason"] for r in jsonl(ROOT / "results" / "host" / "attacks.jsonl") if r["event"] == "verify"}
        reasons |= set(re.findall(r'"([a-z]+(?:-[a-z]+)+)"', (ROOT / "src" / "core" / "verify.c").read_text()))
        wanted = {"sc_" + s for s in scenarios} | {"r_" + r for r in reasons}
        self.assertEqual(sorted(wanted - set(STRINGS["en"])), [])


class Files(unittest.TestCase):
    def test_host_run_files_exist_and_parse(self):
        host = next(s for s in SOURCES["sources"] if s["id"] == "host")
        for key in ("attacks", "crashcut", "attacker"):
            path = (UI / host[key]).resolve()
            self.assertTrue(path.is_file(), host[key])
            if path.suffix == ".jsonl":
                rows = jsonl(path)
                self.assertEqual(rows[0]["event"], "run")
                self.assertEqual(rows[0]["target"], "host")

    def test_every_run_names_all_three_files_inside_results(self):
        ids = [s["id"] for s in SOURCES["sources"]]
        self.assertEqual(len(ids), len(set(ids)))
        for s in SOURCES["sources"]:
            for key in ("attacks", "crashcut", "attacker"):
                self.assertTrue(s[key].startswith("../results/"), s[key])

    def test_page_loads_nothing_from_the_network(self):
        for name, text in (("index.html", HTML), ("app.js", APP), ("style.css", CSS)):
            urls = [u for u in re.findall(r"https?://[^\s\"')]+", text) if u != "http://www.w3.org/2000/svg"]
            self.assertEqual(urls, [], name)
            self.assertNotIn("@import", text, name)

    def test_no_regex_lookbehind_for_older_safari(self):
        self.assertNotIn("(?<", APP)

    def test_fonts_match_their_pins_and_carry_the_licence(self):
        pins = re.findall(r"(?m)^\s+font-file\s+(\S+)\s+([0-9a-f]{64})$", (ROOT / "third_party" / "VERSIONS").read_text())
        self.assertEqual(sorted(p for p, _ in pins), sorted("ui/fonts/" + f.name for f in (UI / "fonts").glob("*.woff2")))
        for rel, digest in pins:
            self.assertEqual(hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), digest, rel)
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", (UI / "fonts" / "OFL.txt").read_text())
        for font in re.findall(r'url\("([^"]+)"\)', CSS):
            self.assertTrue((UI / font).is_file(), font)


if __name__ == "__main__":
    unittest.main()
