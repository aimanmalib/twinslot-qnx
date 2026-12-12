# 0007 A replay dashboard over committed result files, and a tested codelab

Status: accepted.

## Context

The proofs so far are terminal output and Markdown tables. A judge, or anyone learning how an A/B
update survives a crash, should be able to pick one crash point and see what each slot held at that
moment and after the restart. The same view must later show the run on the QNX 8.0 target without
new code. The project also owes a codelab: a reader should change the verifier and prove the change.

## Decision

1. **Replay, never live.** `ui/` is a static page (HTML, CSS, one script, no build step, no network
   loads). It reads JSON lines that the test scripts already know how to write:
   `scripts/run-attacks.sh --jsonl` and `scripts/crashcut.sh --jsonl`, both built on the existing
   `--jsonl` output of `ts-verify` and `ts-run`, plus the attacker's `report.json`. The crash-cut
   file holds the uncut install trace of each trial and one line per cut point, so the page draws the
   slots from the real event order instead of a second model of the installer.
2. **Files, not code, name the runs.** `ui/sources.json` lists each run (host now, QNX next) and its
   three files, and the play pace. A run whose files are missing shows an empty state that names the
   file. Texts live in `ui/strings.json`, English and Malay with the same keys.
3. **Committed results stay current.** The tests regenerate both JSON-lines files and compare them
   with the committed copies, ignoring only the `system` field of the first line. Result files carry
   no clock time and no host name.
4. **Look.** The page keeps the identity already set by the logo and the README pictures: the deep
   green ground, amber for an install in progress, red for a kill or a refusal, green for a slot that
   runs. Geist and Geist Mono are self-hosted because the logo is set in Geist; the mono face is used
   only for data (step names, scenario ids, counts). Both are SIL OFL 1.1, pinned in
   `third_party/VERSIONS`. A design linter flags Geist as common; I keep it for consistency with the
   logo.
5. **Browser walk outside the unit tests.** `scripts/ui-shots.py` (Playwright, Chromium and WebKit)
   clicks through the page at desktop, iPhone 13 and 320 px widths and fails on overflow or a browser
   error. It needs browsers the CI image does not carry, so it is a developer tool, and its
   screenshots are committed in `docs/media/`.
6. **The codelab is a test.** `docs/tutorial.md` adds a `lifetime-too-long` refusal for a timestamp
   that would stay valid longer than a limit in `config/client.conf`. `tests/test_tutorial.py` copies
   the repository, runs the page's attack, applies the page's patch, rebuilds and checks that the
   outputs equal the ones printed on the page. The check itself is not added to the main code: the
   codelab is the reader's exercise, and the main code keeps the six attacks of 0003.

## Not done

- No QNX run is shown yet; the page is ready for `results/qnx/` once the target run writes it.
- The codelab has run on the host only so far.
