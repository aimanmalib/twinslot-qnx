<p align="center"><img src="docs/media/logo.svg" width="112" height="112" alt="twinslot logo"></p>

<h1 align="center">twinslot-qnx</h1>

<p align="center"><img src="https://img.shields.io/badge/licence-Apache--2.0-12261f" alt="Licence: Apache-2.0"> <img src="https://img.shields.io/badge/language-C11-12261f" alt="Language: C11"> <img src="https://img.shields.io/badge/target-QNX%208.0-e8a23a" alt="Target: QNX 8.0"> <img src="https://img.shields.io/badge/educational-prototype-c9553f" alt="Educational prototype, not production automotive software"></p>

<p align="center"><b>A car update client that refuses bad updates and survives a kill at every step</b> · <i>klien kemas kini kereta yang menolak kemas kini palsu dan pulih walaupun dibunuh di setiap langkah</i><br>
<a href="https://youtu.be/VvC5lF1bngM">▶ Video, 132 s</a> · <a href="#replay-dashboard">Demo: replay dashboard</a> · <a href="#see-it-run">Results</a> · <a href="#quick-start">Build and run</a> · <a href="#qnx-connection">QNX connection</a> · <a href="docs/tutorial.md">Codelab</a> · <a href="docs/deck.pdf">Slides (PDF)</a> · <a href="#bahasa-melayu">Bahasa Melayu</a><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a> for the QNX Global Hackathon 2026</p>

**Educational prototype, not production automotive software.** Test keys only. Uptane-style, not a conformant implementation. Nothing here claims compliance with any standard.

twinslot is an over-the-air update client for QNX 8.0, built to refuse 6 update attacks, survive a `kill -9` at every install step, and roll back a broken version.

<p align="center"><img src="docs/media/architecture.svg" width="860" alt="How twinslot works: download, a chain of metadata checks, then install into the inactive slot and boot it on trial under a QNX supervisor"></p>

## Judges in 2 minutes

1. **What:** an over-the-air (OTA) update client for a car computer on QNX 8.0.
   It checks each update first. It writes the new version into a second slot. Then it boots that slot on trial.
2. **The claim I will prove:** six classic update attacks are refused.
   The installer can be killed with `kill -9` at any step, and the car still has a whole version.
   A new version that crashes on its trial boot is rolled back by a QNX supervisor.
3. **What runs today:** the metadata verifier refuses all six attacks in `scenarios/attacks/` and accepts the one good update (7/7 verdicts as expected). The A/B installer is killed at each of its 21 crash points, for a healthy and a faulty new version, and recovers 42 of 42 times. The attacker replays 150 generated broken packages and 0 are accepted. On a real QNX 8.0 target, built there with its own clang, 10 of 10 runs match their scenario: the six attacks refused, the good update committed after a trial boot, two broken version 2 images rolled back, and a write from another process refused with `EACCES` ([RUN.md](results/qnx/RUN.md)). On the target the installer process also gets `kill -9` from another process at each of its 21 crash points, for both new versions, and 44 of 44 cuts recover, including `kill -9` to the resource manager and to the new application on trial ([`crashcut.md`](results/qnx/crashcut.md)). The same 150 attacker packages replayed through the verifier built on the target get the same refusals, 0 accepted, and the codelab's patch builds and refuses its attack there too ([`attacker.md`](results/qnx/attacker.md)). 179 host tests pass. A [replay dashboard](#replay-dashboard) plays the host runs back from the committed result files. See [Status](#status).
4. **Try it:** `make check && bash scripts/run-attacks.sh && bash scripts/crashcut.sh` on any Linux machine with gcc, OpenSSL 3 development files and Python 3.
5. **QNX part:** four QNX processes ([QNX connection](#qnx-connection)) run on the target: a supervisor, a resource manager at `/dev/twinslot`, the installer and a demo app. What I do not claim is in [Honest limits](#honest-limits).

## What it does

A car is updated like a phone now. If an update is fake, old, half-written or broken, the car may not start, or it may run code that nobody signed. twinslot is a small client that shows, on a real QNX 8.0 target, three things a careful update client should do.

**It trusts nothing it downloads.** Metadata comes from two repositories: a Director that says what this car should run, and an Image repository that holds every signed release. Each role is signed by several keys, and the root file says how many signatures each role needs. Versions only go up, every file expires, and the package must match its SHA-256 hash and its length. Six attacks are refused: fake software, rollback to an old version, a frozen repository, mix-and-match of files from different releases, endless data, and a single stolen key.

**It survives a kill at every step.** The new version goes into the inactive slot, A or B. The installer writes a journal of numbered steps. A test kills it with `kill -9` at each step in turn, restarts it, and checks that the system has either the old version or the complete new one, never a half.

**It brings the old version back.** The new version boots on trial. If it sends its heartbeat in time, it is committed. If it crashes or goes silent, the supervisor rolls back and starts the old slot.

A **seeded attacker** generates new broken update packages and replays them through the verifier. Every one must be refused. It has two generators behind one schema of 19 operations: a seeded mutator, which made the committed corpus, and an optional language model that proposes packages. A model can only pick operations from that list.

## See it run

This is a real run of the host build and test suite, drawn by `scripts/term-svg.py` from the commands' own output (durations removed):

<p align="center"><img src="docs/media/attacks.svg" width="560" alt="Terminal: run-attacks.sh, six attacks rejected for six different reasons, update-ok accepted, 7/7"></p>

Each line is one scenario folder: what the car already trusts, what the update server offers, and the verdict it must reach. The six attacks are refused for six different reasons.

Then the installer. `scripts/crashcut.sh` kills it with `SIGKILL` at every crash point of one install, starts it again and checks the device. This is the healthy-trial half of the run; both halves are in [`results/host/crashcut.md`](results/host/crashcut.md):

<p align="center"><img src="docs/media/crashcut.svg" width="560" alt="Terminal: crashcut.sh, the installer killed at each of 21 crash points and recovered every time, 42 of 42 points in the full run"></p>

The same scenarios on the QNX 8.0 target, checked from the committed run files (`results/qnx/`). The `eacces` run is `v2-silent` while another process writes `/dev/twinslot/active`:

<p align="center"><img src="docs/media/qnx-runs.svg" width="560" alt="Terminal: the QNX 8.0 run header, the result checker with 10 of 10 runs matching their scenario, and the resource manager refusing a write with EACCES"></p>

The crash-cut on the QNX target, checked from the committed run files (`results/qnx/crashcut/`). In each cut `ts-agent` stops itself at point k and the run script, another process, sends it `kill -9`; then `ts-launch` starts again and resumes:

<p align="center"><img src="docs/media/qnx-crashcut.svg" width="560" alt="Terminal: on QNX 8.0 the installer holds at crash point 4, gets kill -9, the supervisor sees it end on signal 9, the restart commits version 2; the checker counts 44 of 44 cuts recovered"></p>

The full host suite:

<p align="center"><img src="docs/media/host-tests.svg" width="560" alt="Terminal: make host, then the unittest suite, 179 tests OK"></p>

## Replay dashboard

`ui/` is a small static page that replays the committed runs: pick a crash point and see what the two slots held when the installer was killed, and what the device ran after the restart; then the seven scenarios with their verdicts, and the reasons the attacker's packages were refused. It reads only the JSON lines in `results/` (written by `scripts/run-attacks.sh --jsonl` and `scripts/crashcut.sh --jsonl`) and loads nothing from the network. English and Malay. The dashboard replays the host runs; the QNX 8.0 runs are reported in `results/qnx/RUN.md`, `results/qnx/crashcut.md` and `results/qnx/attacker.md`.

```sh
bash scripts/ui-serve.sh      # then open http://127.0.0.1:8730/ui/
```

<p align="center"><img src="docs/media/dashboard.png" width="760" alt="Replay dashboard: crash point 6 of 21, the installer killed while placing the new image in slot B, and after the restart slot B runs version 2; below, six attacks rejected and the good update accepted"> <img src="docs/media/dashboard-iphone.png" width="240" alt="The same dashboard on an iPhone 13 screen: the crash point grid and slot B half written at point 4"></p>

`python3 scripts/ui-shots.py` drives the page in Chromium and in WebKit (iPhone 13 and a 320 px screen): it switches the trial, clicks a crash point, plays and pauses, changes the language and opens the QNX source (no replay files there, and the page says so), checks that nothing is wider than the screen, and takes these pictures.

## Why QNX

A car update client is a small piece of software with a large blast radius, so I want each part in its own process with the least power it needs. QNX 8.0 gives me the tools for that directly:

- a **resource manager** can publish `/dev/twinslot` as a path and decide in its own `io_open` handler who may write the active and pending slot;
- **pulses** (`MsgSendPulse` to a channel found with `name_attach`) are a cheap heartbeat from the new version to the supervisor during its trial boot;
- `posix_spawn` and `procmgr_ability` let the launcher start each process and then lock what it may do and drop to a normal user.

The verifier and installer stay portable C11, so the same code is tested on a host and then built natively on the target.

## Quick start

Needs gcc, GNU make, OpenSSL 3 development files (`libssl-dev` on Ubuntu) and Python 3.

```sh
make host      # portable core + C test drivers, strict C11 with -Werror
make check     # host build + the Python unittest suite
bash scripts/run-attacks.sh   # the seven update scenarios through ts-verify
bash scripts/crashcut.sh      # kill the installer at every crash point, resume, check
python3 tools/attacker.py replay   # 150 broken packages through ts-verify
```

One scenario by hand, then rebuild them all from `config/release.conf` (same bytes every time):

```sh
build/host/bin/ts-verify --client config/client.conf --scenario scenarios/attacks/rollback
bash scripts/make-attacks.sh
```

One install by hand on a throwaway device folder, killed at crash point 5 and resumed:

```sh
S=scenarios/attacks/update-ok; RUN="build/host/bin/ts-run --client config/client.conf --boot config/boot.conf --scenario $S --dev /tmp/car"
build/host/bin/ts-run --dev /tmp/car --init --image $S/installed/vehicle-app --name vehicle-app --version 1
cp -R $S/trusted /tmp/car/trusted
$RUN --kill-at 5; $RUN --resume; build/host/bin/ts-run --dev /tmp/car --check
```

### Build and run on QNX 8.0

My target is the QNX 8.0 quick start image for x86_64 (QNX SDP 8.0), running in QEMU on a laptop. Its native compiler is QNX clang 22.1.8 (`x86_64-pc-qnx`). The portable core is built with gcc on the host and with that clang on the target, from the same files.

`make qnx` runs natively on the target and stops with a message anywhere else. Three scripts drive the target over SSH as a normal user (alias `qnx-target`, settings in `scripts/qnx-lib.sh`):

```sh
bash scripts/qnx-sync.sh    # copy git HEAD to ~/twinslot/src on the target
bash scripts/qnx-build.sh   # make qnx there, with the target's own clang
bash scripts/qnx-run.sh     # play every scenario, bring back one JSON-lines file per run
bash scripts/qnx-run.sh --crashcut   # kill -9 the installer at every crash point, resume, check
```

Each run is checked against its scenario by `tools/qnx_results.py`. Only `ts-launch` starts with `sudo -n`, and it drops back to the user before it starts anything. At the end the run stops only the pids it recorded. Two trial scenarios in `scenarios/trial/` carry a correctly signed version 2 that crashes (`v2-bad`) or never reports healthy (`v2-silent`); on QNX both must roll back. The kit is tested on the host with a stand-in for `ts-launch` ([ADR 0008](docs/decisions/0008-target-run-kit.md)). The committed target runs are in `results/qnx/`, checked again by the host tests ([ADR 0009](docs/decisions/0009-first-target-runs.md)). The crash-cut runs are in `results/qnx/crashcut/`, checked by `tools/qnx_crashcut.py` ([ADR 0010](docs/decisions/0010-crashcut-on-qnx.md)). CI runs host tests only; no QNX software is used in CI.

To learn the code by changing it, follow the [codelab](docs/tutorial.md): it adds a new refusal to the verifier and proves it with an attack.

## QNX connection

The QNX layer is four small processes in `src/qnx/`. They make no decisions of their own: the update check, the installer and the trial verdict are the same `src/core/` code the host tests prove. Design: [ADR 0005](docs/decisions/0005-qnx-process-map.md).

| QNX feature | Where it is used | State |
|---|---|---|
| `procmgr_ability`, then a switch to the sudo caller's uid | `src/qnx/tsq.c` `tsq_lock_and_drop`: keep only the pathspace ability, deny and lock the rest for every child | run on QNX ([update-ok run](results/qnx/update-ok.jsonl)) |
| Resource manager: `resmgr_attach`, `io_open`, `io_read`, `io_write`, `devctl` | `src/qnx/ts-slotd.c`: `/dev/twinslot/{status,active,pending}`; a write open from any pid except the named installer gets `EACCES` | run on QNX ([eacces run](results/qnx/eacces.jsonl)) |
| `name_attach`, `MsgReceive`, `MsgReply`, timer pulses | `src/qnx/ts-launch.c`: the supervisor that boots a new slot on trial and replies with the verdict of `src/core/trial.c` | run on QNX ([update-ok run](results/qnx/update-ok.jsonl)) |
| `MsgSendPulse` heartbeats | `src/qnx/ts-vehicle-app.c`: the demo application sends one per tick; a crash or silence fails the trial | run on QNX ([update-ok run](results/qnx/update-ok.jsonl)) |
| `name_open`, `MsgSend` | `src/qnx/ts-agent.c`: the installer asks the supervisor for each trial boot | run on QNX ([update-ok run](results/qnx/update-ok.jsonl)) |
| `posix_spawn` | `ts-launch` starts `ts-slotd`, the installer and the application of the active slot | run on QNX ([update-ok run](results/qnx/update-ok.jsonl)) |
| `kill -9` from another process, `waitpid` | `scripts/qnx-cut-on-target.sh` kills the installer at each crash point (it holds there with `SIGSTOP`, `--hold-at`); `ts-launch` reaps it and the next start resumes from the journal | run on QNX: 44 of 44 cuts recover ([`crashcut.md`](results/qnx/crashcut.md)) |
| Native clang build | `make qnx` on the target | built and run on QNX |

On the host, `make qnx-syntax` compiles these files against a small stand-in for the QNX headers (`tests/qnx_shim/`). That catches my own C mistakes. It proves nothing about the real QNX API; the native build does.

To watch a run on the target as it happens, in one readable line per event: `bash scripts/qnx-show.sh update-ok` (also `--cut update-ok 4` for a `kill -9` at crash point 4, `--brief` for one line per scenario, `--attacker` for the attacker corpus). Nothing is written to `results/`. The terminal part of the demo video is this, recorded from `video/steps.txt` ([ADR 0012](docs/decisions/0012-demo-video.md)).

## Status

Counts come from the committed test files.

| Part | State |
|---|---|
| Build skeleton, crypto facade over OpenSSL 3, quality gate, CI | done |
| Metadata verifier (`src/core/meta.c`, `src/core/verify.c`), `ts-repo`, `ts-verify` | done on host: 7/7 scenarios |
| A/B installer (`src/core/slots.c`, `src/core/install.c`), `ts-run`, crash-cut test | done on host: 42/42 crash points recovered ([report](results/host/crashcut.md)) |
| QNX process layer (`src/qnx/`): supervisor, resource manager, installer, demo app | built natively and run on QNX 8.0 ([ADR 0005](docs/decisions/0005-qnx-process-map.md)) |
| Target run kit (`scripts/qnx-*.sh`, `tools/qnx_results.py`, `scenarios/trial/`) | done; tested on the host with a stand-in |
| Runs on a QNX 8.0 target | done: 10/10 runs match ([RUN.md](results/qnx/RUN.md)) |
| Crash-cut on a QNX 8.0 target (`scripts/qnx-cut-on-target.sh`, `tools/qnx_crashcut.py`) | done: 44/44 cuts recovered, the same 21 points per trial as the host ([`crashcut.md`](results/qnx/crashcut.md)) |
| Update under CPU load on a QNX 8.0 target (`scripts/qnx-hog.sh`, `tools/qnx_hog.py`) | done: 30/30 installs `COMMITTED` with a healthy trial while 4 busy loops held every CPU at the update's own priority ([RUN.md](results/qnx/hog/RUN.md)); counts only |
| Seeded attacker (`tools/attacker.py`) | done: 150 broken packages, 0 accepted on the host ([report](results/attacker/REPORT.md), [ADR 0006](docs/decisions/0006-seeded-attacker.md)) and on QNX 8.0 ([`attacker.md`](results/qnx/attacker.md), [ADR 0011](docs/decisions/0011-attacker-and-codelab-on-qnx.md)) |
| Replay dashboard (`ui/`) and codelab (`docs/tutorial.md`) | dashboard done for the host runs ([ADR 0007](docs/decisions/0007-replay-dashboard.md)); codelab run on the host and on QNX 8.0 |

The host suite has 179 tests in total.

## Tests

The host suite has 179 tests in eighteen groups, all run by `make check` and by CI:

- **Build and source rules** (`tests/test_build.py`): strict C11 build, an SPDX header on every own source file, no file over 400 lines, no wall clock in the portable core, QNX code guarded by `__QNX__`, vendored files matching their pins, and no Monocypher source committed.
- **Ed25519** (`tests/test_crypto.py`): the three RFC 8032 section 7.1 vectors, plus refusals for a changed message, one changed signature byte, another public key and an all-zero public key.
- **SHA-256**: the FIPS 180-4 vectors and a comparison with Python's `hashlib` on seeded random input.
- **Update check** (`tests/test_verify.py`, `tests/c/test_verify.c`): each committed scenario reaches its expected verdict, the six attacks fail for six different reasons, the scenarios rebuild byte for byte, and fresh cases built with `ts-repo` cover root rotation (with and without the old keys), Director and Image disagreeing, one key signing twice, oversized, misplaced, truncated or missing metadata, a short image, no update, an older target, and the trusted state after `--commit` (stored when accepted, untouched when refused). Twelve parser cases reject unknown, repeated or missing fields, escapes, loose numbers, trailing documents, bad key ids and unsafe target names.
- **A/B installer** (`tests/test_crashcut.py`): the crash-cut passes at every point for a healthy and a faulty trial, every kind of step is cut, the committed report is current, and a sabotage build that overwrites the state file in place instead of renaming it fails the crash-cut (the test catches what it claims to catch). Device cases: an update commits and leaves the old slot intact, each of the six attacks leaves the device untouched, a faulty trial rolls back and is not retried, an interrupted trial counts as one boot, the boot count comes from `config/boot.conf`, a second install waits while one is in progress, a damaged copy is copied again, and a torn state file is an error, never a guess.
- **QNX layer** (`tests/test_qnx_layer.py`): the trial verdict of `src/core/trial.c` (enough heartbeats in time, silence, a fault, a verdict that never changes), the trial policy in `config/boot.conf`, the demo image behaviour line, the host compile check of `src/qnx/` (and that it catches a planted mistake), the `EACCES` rule in `ts-slotd`, and that the QNX files call the core instead of copying it.
- **Attacker** (`tests/test_attacker.py`): the same seed gives the same corpus, the committed corpus rebuilds from its seed, every operation is tried on its own, the vehicle side is never changed, the schema drops bad model proposals, a fake chat endpoint is called correctly, no broken package is accepted, the committed report is current, and a sabotage build without the image length check is caught.
- **Dashboard** (`tests/test_ui.py`, with `results/` checks in `tests/test_verify.py` and `tests/test_crashcut.py`): English and Malay carry the same texts, every text the page uses exists, every scenario and every refusal reason has a label, the disclaimer is on the page, the result files it replays are current and match a fresh run, it loads nothing from the network, and its fonts match their pins.
- **Codelab** (`tests/test_tutorial.py`): in a scratch copy of the repository, the attack in `docs/tutorial.md` is accepted, the patch on that page applies and builds, the same attack is then refused with the exact output the page shows, and the seven scenarios keep their verdicts.
- **Submission text** (`tests/test_hantar.py`): every number in `docs/hantar/HANTAR.md` is a count recomputed from `results/` or a named version, it makes no claim of a target build before `results/qnx/` exists, every file it names exists, each QNX call it lists is in the file it names, the video link names each part of the recorded take and is the same YouTube link as the top of this README, whose length in seconds is the committed video's, and it carries no timing figure or private name.
- **Target run kit** (`tests/test_qnx_run.py`): the trial scenarios rebuild byte for byte and pass the update check, the result checker passes a good run and fails eleven kinds of bad run, and the on-target script, driven by a stand-in `ts-launch`, hides the host name, reports and stops a pid left alive, stops a run at its time limit and records the `EACCES` probe; the crash-cut script sends `kill -9` only to the held installer it started, then resumes, checks and needs an idle second resume.
- **Target runs** (`tests/test_target_results.py`): `results/qnx/` holds one run for each scenario and the `EACCES` probe, all from one commit on QNX 8.0, every run passes `tools/qnx_results.py`, and `RUN.md` is exactly the report it writes.
- **Target crash-cut** (`tests/test_target_crashcut.py`): `results/qnx/crashcut/` comes from one commit on QNX 8.0, has as many cuts per trial as the host run, passes `tools/qnx_crashcut.py` with `results/qnx/crashcut.md` as its exact report, and fifteen broken copies of the committed runs (no kill, another pid, a missing point, a wrong outcome, a busy second resume and more) each fail the checker.
- **Target update under load** (`tests/test_target_hog.py`): `results/qnx/hog/` comes from one commit on QNX 8.0, its `RUN.md` is what `tools/qnx_hog.py` counts from the runs (30 of 30 good), the busy loops ran at the update's priority, five broken copies are each counted as bad, and no run holds a duration.
- **Target attacker and codelab** (`tests/test_qnx_attacker.py`): the on-target script, run here against the host `ts-verify`, prints the committed host verdict for every package; `tools/qnx_attacker.py` passes a good pair of runs and fails twelve kinds of bad one (an accepted package, another reason than the host, a wrong codelab line and more); `results/qnx/attacker/` comes from QNX 8.0 and `results/qnx/attacker.md` is its exact report.
- **Live view** (`tests/test_show.py`): `tools/ts_show.py` has a reading for every event in the committed QNX runs, prints no pid and no colour unless asked, its one-line summary is each run's last outcome, and `scripts/qnx-show.sh`, with a stand-in ssh, streams a run, passes a crash point to the crash-cut script and refuses a target that is not at HEAD.
- **Demo video kit** (`tests/test_video.py`): `video/cast_cut.py` caps every pause and moves the marks with it, `video/play.sh` types, runs and marks each step, `video/steps.txt` only calls modes of `qnx-show.sh` that exist, the counts and refusal reasons on screen equal `results/qnx/`, the terminal cuts sit on the take's marks, the spoken lines carry no timing figure, and `video/srt.py` writes the captions as SubRip.
- **README pictures** (`tests/test_media.py`): the terminal pictures are valid SVG, its text is escaped, it carries no durations, and every host test count in this README and in the test picture is the number of tests the suite has now.

On the QNX 8.0 target: 10 of 10 runs match their scenario ([RUN.md](results/qnx/RUN.md)), 44 of 44 crash cuts recover ([`crashcut.md`](results/qnx/crashcut.md)), and 0 of 150 attacker packages are accepted ([`attacker.md`](results/qnx/attacker.md)). Each run file starts with `uname -a` (host name replaced) and the commit it ran.

## Honest limits

- This is a teaching prototype for the QNX Global Hackathon. It is not fit for any vehicle, and the keys in this repository are test keys.
- The metadata design follows the Uptane threat model as context. It is **Uptane-style, not a conformant implementation**. It makes no claim about R156, ISO 24089 or ISO 26262.
- On the QNX target I have run the seven update scenarios, two trial boots that must roll back, the `EACCES` probe, the `kill -9` crash-cut, the attacker corpus and the codelab. The language model path of the attacker has not run there. On the host the trial boot is simulated by a flag; on QNX it is the real supervisor.
- On the host and on QNX the cut is a `SIGKILL`, not a power loss: it proves the order of writes and the recovery rule. The `fsync` calls are there for power loss, which no test here simulates.
- The attacker holds no signing keys, so it tests what an attacker on the network can do. The committed corpus comes from the seeded generator; the language model path is optional and its output is not committed.
- The dashboard replays recorded files. It does not run the client, and it shows no timing.

## Why no timing numbers

QNX asks entries not to publish evaluations of QNX's own software (forum topic 45882). This repository has no timing figures yet. Any it adds will be for twinslot's own code.

## Cryptography

I do not write crypto primitives. Ed25519 and SHA-256 come from the platform OpenSSL 3 library (`libcrypto`), on the host and on the QNX 8.0 target alike. One file, `src/core/crypto.c`, talks to it; everything else calls that facade, and a test checks that no other file includes OpenSSL. If a target's OpenSSL ever lacks Ed25519, `make host CRYPTO=monocypher` fetches Monocypher 4.0.2 at build time and checks every file against a pinned checksum; nothing from it is committed. Design decisions are in [`docs/decisions/`](docs/decisions/).

## Third-party code

JSON parsing comes from [jsmn](https://github.com/zserge/jsmn) 1.1.0 (MIT), vendored unchanged in `third_party/vendor/jsmn/`. OpenSSL is a system library and is not vendored. Pins are in `third_party/VERSIONS`; licences and sources are in [THIRD_PARTY.md](THIRD_PARTY.md) and [NOTICE](NOTICE).

## Bahasa Melayu

twinslot-qnx ialah klien kemas kini perisian kereta (OTA) untuk QNX 8.0. Ia menyemak setiap kemas kini sebelum menyentuh kereta, menulis versi baharu ke slot kedua, dan memulakannya secara percubaan. Enam serangan kemas kini ditolak, pemasang boleh dibunuh dengan `kill -9` pada setiap langkah tanpa meninggalkan versi separuh, dan versi baharu yang rosak semasa but percubaan dikembalikan ke versi lama. Hari ini bahagian hos berjalan: pengesah menolak enam serangan, pemasang yang dibunuh pada setiap 21 titik pulih 42 daripada 42 kali, dan penyerang bersemai menghasilkan 150 pakej rosak yang semuanya ditolak (179 ujian lulus). Papan pemuka `ui/` memainkan semula larian itu dalam bahasa Inggeris dan Melayu, dan codelab `docs/tutorial.md` menunjukkan cara menambah semakan baharu. Pada sasaran QNX 8.0 sebenar, 10 daripada 10 larian sepadan dengan senarionya, termasuk tulisan proses lain yang ditolak dengan `EACCES`, pemasang yang menerima `kill -9` daripada proses lain pada setiap titik pulih 44 daripada 44 kali, dan 150 pakej penyerang yang sama tetap ditolak semuanya. Ini prototaip pendidikan, bukan perisian kereta pengeluaran.

## Work with Sasa Teguh

I built this project. I run [Sasa Teguh](https://sasateguh.com), a studio in Malaysia that builds websites found on Google and in AI answers, and sets up systems like this one for businesses.

[Book a call](https://sasateguh.com/book) · hello@sasateguh.com · [More from Sasa Teguh](https://github.com/sasateguh)

## Licence

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).
