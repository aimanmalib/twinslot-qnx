# Changelog

All notable changes to this project are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-15

First tagged release, made when the repository became public for the QNX Global Hackathon. Everything below is in it.

### Added

- Image gallery for the submission form: 8 cards at 1500 x 1000 in `docs/gallery/devpost/`, rendered by `scripts/gallery.py` from committed results, and `docs/hantar/BORANG.md` (decision 0017).
- Slides: `docs/deck.pdf` (7 slides, built from `deck/kandungan.json`), linked from the README header.
- Update under CPU load on the QNX 8.0 target: `scripts/qnx-hog.sh` installs the good update 30 times while 4 busy loops hold every CPU at the update's own priority. 30 of 30 runs commit with a healthy trial, end cleanly and leave nothing behind (`results/qnx/hog/RUN.md`, `tests/test_target_hog.py`). Counts only, no durations ([ADR 0016](docs/decisions/0016-update-under-cpu-load-counts-only.md)).

### Changed

- README: the dashboard section says that the dashboard replays the host runs, and names the three files that report the QNX 8.0 runs.
- Architecture figure: the install and trial-boot layer is marked as run on QNX 8.0, and the attacker is named a seeded attacker; the gallery card and the slides are rendered again from it.
- Submission text: the Potential Impact paragraph names the over-the-air update case for cars and the QNX timer pulse that ends a silent trial boot ([ADR 0015](docs/decisions/0015-seeded-attacker-and-licence-wording.md)).
- README: the timing note follows QNX forum topic 45882; no timing figures are added.
- Wording: the attacker is named a seeded attacker in README and submission text; test_hantar follows the new sentence.
- Submission text: the project description in `docs/hantar/HANTAR.md` is shortened to under 900 words; every recomputed count, credit and judging criterion stays ([ADR 0014](docs/decisions/0014-shorter-description.md)).

### Added

- Live view and demo video kit: `scripts/qnx-show.sh` streams one run on the QNX target through `tools/ts_show.py` (one readable line per event, no pids); `video/` records `video/steps.txt` on the target with asciinema, caps every pause (`video/cast_cut.py`), and holds the scene words, voice lines and cut points in `video/filem.json` and `video/skrip.json`; captions as `video/demo.srt` ([ADR 0012](docs/decisions/0012-demo-video.md)).
- Attacker corpus and codelab on the QNX target: `scripts/qnx-attacker.sh` replays the 150 committed packages through the `ts-verify` built on the target (0 accepted, every reason the same as on the host) and runs the codelab of `docs/tutorial.md` in a scratch copy there; `tools/qnx_attacker.py` checks both and writes `results/qnx/attacker.md` (ADR 0011). `tools/attacker.py replay --jsonl`, `tools/codelab.py`.
- Crash-cut on the QNX target: `scripts/qnx-run.sh --crashcut` holds `ts-agent` at each crash point (`--hold-at`) and sends it `kill -9` from another process, then resumes and checks the device; also `kill -9` to `ts-slotd` and to the new application on trial. 44 of 44 cuts recover on QNX 8.0 (`results/qnx/crashcut.md`, checked by `tools/qnx_crashcut.py`).
- Target run kit: `scripts/qnx-sync.sh`, `qnx-build.sh`, `qnx-run.sh` and `qnx-on-target.sh` copy HEAD to the QNX target, build it natively, play each scenario and stop only the pids the run started; `tools/qnx_results.py` checks each run against its scenario and writes `results/qnx/RUN.md`. Trial scenarios `scenarios/trial/v2-bad` and `v2-silent` (`scripts/make-trial.sh`). `ts-launch` reports its pid. Tested on the host with a stand-in `ts-launch` (`tests/test_qnx_run.py`, ADR 0008); `qnx-run.sh` stops with a message outside a git checkout.
- Devpost submission text `docs/hantar/HANTAR.md` (Automotive & Mobility, codelab and QNX-specific bonus fields) and `docs/hantar/youtube-description.txt`; `tests/test_hantar.py` recomputes every count in it from `results/`, accepts no other number except named versions, and refuses target-build claims until `results/qnx/` exists.
- Replay dashboard `ui/` (static, English and Malay, no network loads): crash points with both slots before and after the restart, the seven scenarios, and the attacker's refusal reasons, read from `results/host/attacks.jsonl`, `results/host/crashcut.jsonl` and `results/attacker/report.json`. `scripts/ui-serve.sh` serves it; `scripts/ui-shots.py` clicks through it in Chromium and WebKit and takes the screenshots.
- `--jsonl` output for `scripts/run-attacks.sh` and `scripts/crashcut.sh`; the committed files are checked against a fresh run.
- Codelab `docs/tutorial.md`: add a `lifetime-too-long` refusal and prove it with an attack; `tests/test_tutorial.py` runs it end to end.

- AI attacker `tools/attacker.py`: 19 server-side operations behind one schema, a seeded corpus of 150 broken packages (`scenarios/generated/`), optional proposals from an OpenAI-compatible model, a replay report in `results/attacker/` (0 accepted) and a sabotage build without the image length check that the corpus catches.
- QNX process layer in `src/qnx/`: `ts-launch` (abilities locked, uid dropped, trial boot supervisor on pulses and a timer), `ts-slotd` (resource manager for `/dev/twinslot`, `EACCES` for any writer but the installer), `ts-agent` (the core installer with QNX hooks) and `ts-vehicle-app`. Trial verdict and demo image behaviour in the portable `src/core/trial.c`; trial policy in `config/boot.conf`; host compile check `make qnx-syntax`.
- A/B installer with a numbered step journal, whole-file state writes and a trial-boot policy in `config/boot.conf`; `ts-run` host harness.
- Crash-cut test: the installer is killed at every crash point and must recover (42 of 42 on the host), with a sabotage build proving the test catches torn writes.
- Uptane-style metadata verifier: strict parser, Director and Image checks, root rotation, named refusal reasons, trusted state stored only after an accepted check.
- `ts-repo` (TEST repository publisher with rebuildable test keys), `ts-verify`, and seven scenarios: six attacks refused, one good update accepted.
- README for judges: what the project proves, honest limits, architecture picture and a real host test run.
- Community files: contributing guide, code of conduct, security policy, issue and pull request templates.
- Crypto facade over the platform OpenSSL 3 library: Ed25519 and SHA-256 through EVP, tested with RFC 8032 and FIPS 180-4 vectors.
- Build skeleton with strict C11, a local quality gate and host CI.

### Removed

- Vendored Monocypher. It is now an optional build-time fetch with pinned checksums.
