# Submission text: twinslot-qnx

## How to use this file

This is the text for the QNX Global Hackathon form on Devpost, one section per form field, for the
Automotive & Mobility category. Copy each field as it is. The description is the part between the two
comment markers in "About the project". Every count in it comes from the committed results under
`results/`, and `tests/test_hantar.py` recomputes them, so a stale number fails the host tests.

This is the full version, written after the QNX 8.0 target runs and the demo video. The target runs are
committed in `results/qnx/` (`RUN.md`, `crashcut.md`, `attacker.md`), and the video shows the same runs
live in a terminal.

## Project name

twinslot-qnx

## Tagline

A car update client for QNX 8.0 that refuses fake updates, survives a kill at every install step and rolls back a broken version.

## Category

Automotive & Mobility. Bonus prizes this entry fits: Best Codelab / Tutorial, and Best use of
QNX-specific Technologies.

## Links

- Repository: https://github.com/aimanmalib/twinslot-qnx
- Tutorial (codelab): https://github.com/aimanmalib/twinslot-qnx/blob/main/docs/tutorial.md
- Results: https://github.com/aimanmalib/twinslot-qnx/tree/main/results
- Video (YouTube): https://youtu.be/VvC5lF1bngM. Most of it is one live terminal
  take on the QNX 8.0 target: the six attacks refused, the good update committed, a `kill -9` to the
  installer mid-install and the resume, a broken new version rolled back, the `EACCES` probe and the
  attacker corpus. Each command in it is listed in `video/steps.txt` and can be run again.

## About the project

<!-- huraian mula -->
**Educational prototype, not production automotive software.** Test keys only. Uptane-style, not a conformant implementation.

## Inspiration

A fake, old, half-written or broken update can stop a car starting, or run code nobody signed. The
fixes are public: sign every file, let versions only go up, write the new version beside the old one,
and keep the old one until the new one works. I wanted them together in one small client on QNX 8.0.

## What it does

twinslot checks every update before it touches the car. A Director says what this car should run; an
Image repository holds every signed release. Each role is signed by several keys, versions only go
up, files expire, and the package must match its SHA-256 hash and length.

Seven update scenarios are committed in `scenarios/attacks/`. Six are attacks: fake software, rollback,
a frozen repository, mix-and-match, endless data and one stolen key. All 6 are refused, each for a
different reason, and the good update is accepted: 7/7 verdicts as expected. On the QNX target, adding
two trial boots and a probe, that gives 10 of 10 runs that match their scenario.

It installs into the inactive slot with a numbered journal. A test sends `kill -9` at each of its 21
crash points, for a healthy and a faulty version. It recovers 42 of 42 times: old version or complete
new one, never a half. The new version boots on trial and is rolled back if it crashes or goes silent.

A seeded attacker builds broken packages from a schema of 19 operations. Its corpus has 150 of them, and
0 are accepted. A dashboard in `ui/` replays the result files in English and Malay.

## How I built it

Portable C11 in `src/core/`, built with gcc on the host and native clang on the QNX target. Ed25519 and
SHA-256 come from the platform OpenSSL 3 library behind `src/core/crypto.c`; I wrote no crypto. JSON
parsing is jsmn 1.1.0, vendored unchanged. The clock is a parameter, so tests repeat exactly. State is
written with `fsync` and `rename`. The demo video records `scripts/qnx-show.sh` on the target.

## QNX connection

Four processes in `src/qnx/` call the same `src/core/` code the host tests prove:

- `ts-launch`, the supervisor: `name_attach`, heartbeat and timer pulses via `MsgReceive`, the verdict
  of `src/core/trial.c`, and `posix_spawn` after `procmgr_ability` locks each child.
- `ts-slotd`, a resource manager for `/dev/twinslot/{status,active,pending}`: `io_open` refuses
  writers other than the installer with `EACCES`.
- `ts-agent`, the installer: `name_open` and `MsgSend` for each trial boot.
- `ts-vehicle-app`, the demo app: one `MsgSendPulse` heartbeat per tick.

Built natively on a QNX 8.0 target by `scripts/qnx-run.sh`, 10 of 10 runs match their scenario
(`results/qnx/RUN.md`), including two supervisor rollbacks and a foreign write refused with `EACCES`.

With `--crashcut`, another process sends `ts-agent` a `kill -9` at each crash point. 44 of 44 cuts
recover (`results/qnx/crashcut.md`): the host's 21 points for both versions, plus kills to `ts-slotd`
and to the application on trial.

`scripts/qnx-attacker.sh` replays all 150 broken packages of the attacker corpus through the `ts-verify`
built on the target, 0 accepted, each for the host's reason, and runs the codelab there
(`results/qnx/attacker.md`).

## Challenges I ran into

A kill is only proven safe at every moment if the test kills at every moment, so every write is a
numbered crash point. Each main claim has a sabotage build the test must catch. Every result is a count:
I have not timed twinslot's own code. QNX asks entries not to publish evaluations of QNX's own software
(forum topic 45882).

## Accomplishments that I'm proud of

6 attacks refused for 6 different reasons, 42 of 42 crash points recovered, 150 generated broken
packages with 0 accepted (and 0 of the same 150 on the QNX target), 10 of 10 QNX target runs that match their scenario, and 44 of 44 crash cuts
recovered on the QNX target, all from committed files that the tests recompute.

## What I learned

The order of writes matters most. The pointer to the new slot changes last, in one rename, and the old
slot stays until the new one runs.

## What's next

A power-cut test on a real board, and attacker operations that stretch metadata lifetimes.

## Limitations

- A teaching prototype with test keys, not fit for any vehicle.
- Uptane-style, not a conformant implementation. No claim about R156, ISO 24089 or ISO 26262.
- The attacker's language model path has not run on QNX.
- The cut is a `SIGKILL`, not a power loss.
- The dashboard replays files; it does not run the client.

## How it meets the judging criteria

**Technological Implementation.** One portable core proven by host tests, called (not copied) by four
QNX processes.

**Design.** Each process holds only the power it needs. Changeable values live in `config/` or
`ui/strings.json`, not in code.

**Potential Impact.** Cars now get software over the air, and a bad update can leave a control unit
that will not start. twinslot shows the three things an update client must get right on the device:
refuse a fake package, survive a cut at every write, and roll back a version that crashes or goes
silent on its trial boot. On QNX the trial verdict is a deadline: a timer pulse in
`src/qnx/ts-launch.c` decides that a silent version has failed. It is an educational prototype.

**Innovation.** The tests kill the installer at every crash point, and the attacker keeps generating
broken packages that must all be refused.
<!-- huraian akhir -->

## Built with

qnx, qnx-sdp-8.0, qemu, c11, openssl, jsmn, python, html, javascript, github-actions

## Build and run (form field: QNX version, target, toolchain)

```text
Written for QNX SDP 8.0. Target: the QNX quick-start target image (QSTI) for x86_64, running in QEMU.
Toolchain: built on the target with its native clang 22.1.8 (x86_64-pc-qnx); target runs are in
results/qnx/. Host: gcc, GNU make, OpenSSL 3
development files and Python 3. Steps: git clone https://github.com/aimanmalib/twinslot-qnx, then
make check, bash scripts/run-attacks.sh, bash scripts/crashcut.sh and python3 tools/attacker.py replay.
On the target: scripts/qnx-sync.sh, scripts/qnx-build.sh (make qnx) and scripts/qnx-run.sh. The README section "Quick start" and docs/tutorial.md list every command.
```

## How it meets the main technology requirement (form field, with files)

```text
Built and run on QNX SDP 8.0 (QSTI x86_64 in QEMU) with the target's native clang; 10 of 10 target
runs match their scenario (results/qnx/RUN.md).
QNX-specific files: src/qnx/ts-slotd.c (resource manager, io_open EACCES rule), src/qnx/ts-launch.c
(name_attach, MsgReceive, timer pulses), src/qnx/tsq.c (posix_spawn, procmgr_ability, drop to a normal
user), src/qnx/ts-agent.c (name_open, MsgSend), src/qnx/ts-vehicle-app.c (MsgSendPulse heartbeats).
```

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- The survey questions and eligibility checkboxes: my own answers.
- Submit: I press it myself.
