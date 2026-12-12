# Submission text: twinslot-qnx

## How to use this file

This is the text for the QNX Global Hackathon form on Devpost, one section per form field, for the
Automotive & Mobility category. Copy each field as it is. The description is the part between the two
comment markers in "About the project". Every count in it comes from the committed results under
`results/`, and `tests/test_hantar.py` recomputes them, so a stale number fails the host tests.

This is the short version, written before the first run on a QNX 8.0 target. When the target results
land in `results/qnx/`, the sections "QNX connection", "Limitations" and the two form fields at the end
are updated from them.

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
- Video (YouTube): the link is added here when the video is uploaded.

## About the project

<!-- huraian mula -->
**Educational prototype, not production automotive software.** Test keys only. Uptane-style, not a conformant implementation.

## Inspiration

A car is updated like a phone now. If an update is fake, old, half-written or broken, the car may not
start, or it may run code that nobody signed. The ideas that prevent this are public: sign every file,
let versions only go up, write the new version beside the old one, and keep the old one until the new
one proves it works. I wanted to see them work together in one small client on QNX 8.0, where each part
can run as its own process with only the power it needs.

## What it does

twinslot checks every update before it touches the car. Metadata comes from two repositories: a Director
that says what this car should run, and an Image repository that holds every signed release. Each role
is signed by several keys, versions only go up, every file expires, and the package must match its
SHA-256 hash and its length.

Seven update scenarios are committed in `scenarios/attacks/`. Six are attacks: fake software, rollback to
an old version, a frozen repository, mix-and-match of files from different releases, endless data, and a
single stolen key. All 6 are refused, each for a different reason, and the one good update is accepted:
7/7 verdicts as expected.

Then it installs into the inactive slot, A or B, with a journal of numbered steps. A test kills the
installer with `kill -9` at each of its 21 crash points, for a healthy and for a faulty new version,
starts it again and checks the device. It recovers 42 of 42 times: the car has either the old version or
the complete new one, never a half.

The new version boots on trial. If it sends its heartbeats in time it is committed. If it crashes or goes
silent, the supervisor rolls back to the old slot.

An AI attacker generates broken update packages and replays them through the verifier. It picks only
from a schema of 19 operations. The committed corpus has 150 broken packages from a seeded generator,
and 0 are accepted. An optional language model path proposes packages through the same schema.

A replay dashboard in `ui/` plays these runs back from the committed result files, in English and Malay.

## How I built it

Portable C11 for the verifier and the installer (`src/core/`), built with gcc on a Linux host. The same
files are written to be built on the QNX target with its native clang; those results are still pending. Ed25519 and SHA-256 come from the platform OpenSSL 3
library behind one file, `src/core/crypto.c`; I wrote no crypto primitives. JSON parsing is jsmn 1.1.0,
vendored unchanged. The clock for expiry checks is passed in as a parameter, so the core never reads the
wall clock and every test is repeatable.

The installer writes its state file with write, `fsync` and `rename`, and every step is numbered in a
journal. The crash-cut test kills it at each step, resumes, and checks the slots. A sabotage build that
overwrites the state file in place is caught by the same test, so the test catches what it claims to.

The host tests use Python `unittest` and C test drivers. CI runs them on Ubuntu; no QNX software runs in
CI. The attacker and the dashboard use the Python standard library and plain HTML and JavaScript.

## QNX connection

The QNX layer is four small processes in `src/qnx/`. They make no decisions of their own: they call the
same `src/core/` code the host tests prove.

- `ts-launch`: the supervisor. It finds its channel with `name_attach`, boots a new slot on trial, counts
  heartbeat pulses with `MsgReceive` and timer pulses, and replies with the verdict of `src/core/trial.c`.
  It starts every other process with `posix_spawn` after `procmgr_ability` locks what they may do.
- `ts-slotd`: a resource manager that publishes `/dev/twinslot/{status,active,pending}`. Its `io_open`
  handler refuses a write open with `EACCES` unless it comes from the named installer.
- `ts-agent`: the installer. It asks the supervisor for each trial boot with `name_open` and `MsgSend`.
- `ts-vehicle-app`: the demo application. It sends one `MsgSendPulse` heartbeat per tick.

This layer is written and compile-checked on the host. Its native build and runs on a QNX 8.0 target
come next, and their results will be committed under `results/qnx/`.

## Challenges I ran into

Proving that a kill at any moment is safe needs a test that kills at every moment, not a few chosen
ones. I numbered every write of the installer as a crash point and made the test walk all of them. A
test can also pass for the wrong reason, so the main claims have a sabotage build next to them that the
test must catch: an installer that overwrites its state file in place, and a verifier without the image
length check.

The license does not allow timing numbers for QNX software, so every result is a count of scenarios or
crash points, and the result files carry no clock times.

## Accomplishments that I'm proud of

6 attacks refused for 6 different reasons, 42 of 42 crash points recovered, and 150 generated broken
packages with 0 accepted, all from committed files that the tests recompute.

## What I learned

The order of writes matters more than the writes. A new version in the other slot is only safe if the
pointer to it changes last, in one rename, and the old slot is kept until the new one proves it runs.

## What's next

The native build and the same scenarios on a QNX 8.0 target, then the crash-cut there with `kill -9` on
the real installer process, and the attacker corpus replayed on the target.

## Limitations

- A teaching prototype. It is not fit for any vehicle, and the keys in the repository are test keys.
- Uptane-style, not a conformant implementation. No claim about R156, ISO 24089 or ISO 26262.
- Today the host part runs. The QNX layer is written and compile-checked on the host; its target runs come next.
- The cut is a `SIGKILL`, not a power loss: it proves the order of writes and the recovery rule.
- The dashboard replays recorded files. It does not run the client and shows no timing.

## How it meets the judging criteria

**Technological Implementation.** One portable core proven by host tests, and a QNX layer of four
processes (resource manager, supervisor with pulses, installer, demo app) that calls it instead of
copying it.

**Design.** Each process holds only the power it needs, and every value that may change (release,
boot trial, interface text) lives in `config/` or `ui/strings.json`, not in code.

**Potential Impact.** The same three habits (check before install, write beside the old version, keep
the old one until the new one runs) apply to any device that updates itself in the field.

**Innovation.** The tests do not pick a few crash moments; they kill the installer at every one, and an
attacker keeps generating new broken packages that must all be refused.
<!-- huraian akhir -->

## Built with

qnx, qnx-sdp-8.0, qemu, c11, openssl, jsmn, python, html, javascript, github-actions

## Build and run (form field: QNX version, target, toolchain)

```text
Written for QNX SDP 8.0. Target: the QNX quick-start target image (QSTI) for x86_64, running in QEMU.
Toolchain: to be built on the target with its native clang 22.1.8 (x86_64-pc-qnx); target results are
pending in results/qnx/. Host: gcc, GNU make, OpenSSL 3
development files and Python 3. Steps: git clone https://github.com/aimanmalib/twinslot-qnx, then
make check, bash scripts/run-attacks.sh, bash scripts/crashcut.sh and python3 tools/attacker.py replay.
make qnx is the target build step. The README section "Quick start" and docs/tutorial.md list every command.
```

## How it meets the main technology requirement (form field, with files)

```text
It is written for QNX SDP 8.0 (QSTI x86_64 in QEMU), to be built on the target with its native clang;
target results are pending in results/qnx/.
QNX-specific files: src/qnx/ts-slotd.c (resource manager, io_open EACCES rule), src/qnx/ts-launch.c
(name_attach, MsgReceive, timer pulses), src/qnx/tsq.c (posix_spawn, procmgr_ability, drop to a normal
user), src/qnx/ts-agent.c (name_open, MsgSend), src/qnx/ts-vehicle-app.c (MsgSendPulse heartbeats).
```

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- The survey questions and eligibility checkboxes: my own answers.
- Submit: I press it myself.
