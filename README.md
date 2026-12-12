<p align="center"><img src="docs/media/logo.svg" width="112" height="112" alt="twinslot logo"></p>

<h1 align="center">twinslot-qnx</h1>

<p align="center"><img src="https://img.shields.io/badge/licence-Apache--2.0-12261f" alt="Licence: Apache-2.0"> <img src="https://img.shields.io/badge/language-C11-12261f" alt="Language: C11"> <img src="https://img.shields.io/badge/target-QNX%208.0-e8a23a" alt="Target: QNX 8.0"> <img src="https://img.shields.io/badge/educational-prototype-c9553f" alt="Educational prototype, not production automotive software"></p>

<p align="center"><b>A car update client that refuses bad updates and survives a kill at every step</b> · <i>klien kemas kini kereta yang menolak kemas kini palsu dan pulih walaupun dibunuh di setiap langkah</i><br>
<a href="#see-it-run">Demo: host test run</a> · <a href="#quick-start">Quick start</a> · <a href="#qnx-connection">QNX connection</a> · <a href="#status">Status</a> · <a href="#bahasa-melayu">Bahasa Melayu</a><br>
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
3. **What runs today:** the metadata verifier refuses all six attacks in `scenarios/attacks/` and accepts the one good update (7/7 verdicts as expected), and 53 host tests pass. This runs on a host so far. See [Status](#status).
4. **Try it:** `make check && bash scripts/run-attacks.sh` on any Linux machine with gcc, OpenSSL 3 development files and Python 3.
5. **QNX part:** the process layer and runs on a real QNX 8.0 target are planned and marked as such below. Results from the target will be committed under `results/qnx/`. What I do not claim is in [Honest limits](#honest-limits).

## What it does

A car is updated like a phone now. If an update is fake, old, half-written or broken, the car may not start, or it may run code that nobody signed. twinslot is a small client that shows, on a real QNX 8.0 target, three things a careful update client should do.

**It trusts nothing it downloads.** Metadata comes from two repositories: a Director that says what this car should run, and an Image repository that holds every signed release. Each role is signed by several keys, and the root file says how many signatures each role needs. Versions only go up, every file expires, and the package must match its SHA-256 hash and its length. Six attacks are refused: fake software, rollback to an old version, a frozen repository, mix-and-match of files from different releases, endless data, and a single stolen key.

**It survives a kill at every step.** The new version goes into the inactive slot, A or B. The installer writes a journal of numbered steps. A test kills it with `kill -9` at each step in turn, restarts it, and checks that the system has either the old version or the complete new one, never a half.

**It brings the old version back.** The new version boots on trial. If it sends its heartbeat in time, it is committed. If it crashes or goes silent, the supervisor rolls back and starts the old slot.

An **AI attacker** generates new broken update packages and replays them through the verifier. Every one must be refused.

## See it run

This is a real run of the host build and test suite, drawn by `scripts/term-svg.py` from the commands' own output (durations removed):

<p align="center"><img src="docs/media/attacks.svg" width="560" alt="Terminal: run-attacks.sh, six attacks rejected for six different reasons, update-ok accepted, 7/7"></p>

Each line is one scenario folder: what the car already trusts, what the update server offers, and the verdict it must reach. The six attacks are refused for six different reasons. The full host suite:

<p align="center"><img src="docs/media/host-tests.svg" width="560" alt="Terminal: make host, then the unittest suite, 53 tests OK"></p>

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
```

One scenario by hand, then rebuild them all from `config/release.conf` (same bytes every time):

```sh
build/host/bin/ts-verify --client config/client.conf --scenario scenarios/attacks/rollback
bash scripts/make-attacks.sh
```

`make qnx` runs natively on a QNX 8.0 target with its own clang and stops with a message anywhere else. CI runs host tests only; no QNX software is used in CI.

## QNX connection

All planned until the QNX layer lands. The file names below are the plan of record, not code that exists today.

| QNX feature | Where it will be used | State |
|---|---|---|
| Resource manager, `resmgr_attach`, `io_open` | `src/qnx/ts-slotd`: `/dev/twinslot/{status,active,pending}`, `EACCES` for any writer except the agent | planned |
| `name_attach`, `MsgSendPulse` | trial boot heartbeat from the vehicle app to the launcher | planned |
| `posix_spawn`, `procmgr_ability` | `src/qnx/ts-launch`: start the processes, lock abilities, drop the uid | planned |
| Native clang build | `make qnx` on the target | planned |

## Status

Counts come from the committed test files.

| Part | State |
|---|---|
| Build skeleton, crypto facade over OpenSSL 3, quality gate, CI | done |
| Metadata verifier (`src/core/meta.c`, `src/core/verify.c`), `ts-repo`, `ts-verify` | done on host: 7/7 scenarios, 53 host tests pass |
| A/B installer with the kill-at-every-step test | planned |
| QNX process layer and runs on a QNX 8.0 target | planned |
| AI attacker | planned |

## Tests

The host suite has 53 tests in five groups, all run by `make check` and by CI:

- **Build and source rules** (`tests/test_build.py`): strict C11 build, an SPDX header on every own source file, no file over 400 lines, no wall clock in the portable core, QNX code guarded by `__QNX__`, vendored files matching their pins, and no Monocypher source committed.
- **Ed25519** (`tests/test_crypto.py`): the three RFC 8032 section 7.1 vectors, plus refusals for a changed message, one changed signature byte, another public key and an all-zero public key.
- **SHA-256**: the FIPS 180-4 vectors and a comparison with Python's `hashlib` on seeded random input.
- **Update check** (`tests/test_verify.py`, `tests/c/test_verify.c`): each committed scenario reaches its expected verdict, the six attacks fail for six different reasons, the scenarios rebuild byte for byte, and fresh cases built with `ts-repo` cover root rotation (with and without the old keys), Director and Image disagreeing, one key signing twice, oversized, misplaced, truncated or missing metadata, a short image, no update, an older target, and the trusted state after `--commit` (stored when accepted, untouched when refused). Twelve parser cases reject unknown, repeated or missing fields, escapes, loose numbers, trailing documents, bad key ids and unsafe target names.
- **README pictures** (`tests/test_media.py`): the terminal picture is valid SVG, its text is escaped, and it carries no durations.

Counts from the installer and the QNX target will be added here as they land.

## Honest limits

- This is a teaching prototype for the QNX Global Hackathon. It is not fit for any vehicle, and the keys in this repository are test keys.
- The metadata design follows the Uptane threat model as context. It is **Uptane-style, not a conformant implementation**. It makes no claim about R156, ISO 24089 or ISO 26262.
- Today only the host part runs: the verifier and the attack scenarios. The QNX process layer and the A/B installer are not built yet. Until they are, every QNX sentence on this page describes a plan, and the [Status](#status) table says so.
- I publish no timing or performance numbers for QNX software. Results are counts of scenarios that passed or failed.

## Cryptography

I do not write crypto primitives. Ed25519 and SHA-256 come from the platform OpenSSL 3 library (`libcrypto`), on the host and on the QNX 8.0 target alike. One file, `src/core/crypto.c`, talks to it; everything else calls that facade, and a test checks that no other file includes OpenSSL. If a target's OpenSSL ever lacks Ed25519, `make host CRYPTO=monocypher` fetches Monocypher 4.0.2 at build time and checks every file against a pinned checksum; nothing from it is committed. Design decisions are in [`docs/decisions/`](docs/decisions/).

## Third-party code

JSON parsing comes from [jsmn](https://github.com/zserge/jsmn) 1.1.0 (MIT), vendored unchanged in `third_party/vendor/jsmn/`. OpenSSL is a system library and is not vendored. Pins are in `third_party/VERSIONS`; licences and sources are in [THIRD_PARTY.md](THIRD_PARTY.md) and [NOTICE](NOTICE).

## Bahasa Melayu

twinslot-qnx ialah klien kemas kini perisian kereta (OTA) untuk QNX 8.0. Ia menyemak setiap kemas kini sebelum menyentuh kereta, menulis versi baharu ke slot kedua, dan memulakannya secara percubaan. Enam serangan kemas kini ditolak, pemasang boleh dibunuh dengan `kill -9` pada setiap langkah tanpa meninggalkan versi separuh, dan versi baharu yang rosak semasa but percubaan dikembalikan ke versi lama. Hari ini hanya bahagian hos berjalan (27 ujian lulus); lapisan QNX sedang dibina. Ini prototaip pendidikan, bukan perisian kereta pengeluaran.

## Work with Sasa Teguh

I built this project. I run [Sasa Teguh](https://sasateguh.com), a studio in Malaysia that builds websites found on Google and in AI answers, and sets up systems like this one for businesses.

[Book a call](https://sasateguh.com/book) · hello@sasateguh.com · [More from Sasa Teguh](https://github.com/sasateguh)

## Licence

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).
