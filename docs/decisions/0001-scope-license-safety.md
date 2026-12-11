# 0001 — Scope, licence, language and safety rules

Status: accepted

## Context

twinslot-qnx is an educational OTA update client for QNX 8.0. It must be easy to rebuild and
check, must not overclaim, and must respect the QNX licence terms for published results.

## Decision

1. **Scope.** One idea: verify update metadata in the style of Uptane, install into an A/B slot
   pair with a journal that survives `kill -9` at every step, and recover the old slot when a
   trial boot fails. Out of scope: real vehicle hardware, network servers, CAN / SOME-IP / UDS,
   hypervisors, custom boot images, delta updates, image encryption.
2. **Licence.** Apache-2.0 for my code. Vendored code keeps its own licence (`NOTICE`).
3. **Language.** C11 for everything that runs on the target. `src/core/` and `tools/` are
   portable POSIX and are built and tested on a Linux host with gcc. `src/qnx/` is guarded by
   `#if defined(__QNX__)` and is built natively on the target. Verification and the installer
   state machine live once, in `src/core/`; the QNX layer calls them. Each own source file stays
   at or below 400 lines.
4. **Clock is a parameter.** The core never reads the wall clock. Expiry checks receive "now"
   from the caller, so tests are deterministic.
5. **Crypto is vendored, not invented.** Monocypher (Ed25519, SHA-512) and jsmn (JSON) are copied
   unchanged from named upstream tags into `third_party/vendor/`, with checksums in
   `third_party/VERSIONS`. RFC 8032 test vectors pass on the host before the code is used.
   Keys in this repository are test keys and are labelled so.
6. **Values live in files.** Release values go in `config/release.conf`, trial-boot values in
   `config/boot.conf`, user-interface text in `ui/strings.json`. Code reads them.
7. **No timing numbers.** Logs and results count steps and ticks. I publish no QNX timing or
   performance figures and no comparison of QNX against another OS. Counts of my own scenarios
   (attacks refused, cut points recovered) are fine.
8. **No compliance claims.** Uptane, UNECE R156 and ISO 24089 are cited as context only. The
   project is "Uptane-style, not a conformant implementation". Every public surface carries
   "Educational prototype — not production automotive software".
9. **Tests.** Host tests are Python `unittest` driving `make host` and small C test drivers in
   `tests/c/`. `bash scripts/gerbang-ujian.sh` passes before every commit. CI runs host tests
   only.

## Consequences

Anyone can rebuild and test the core without QNX. Runs on a QNX target are recorded by a script
into `results/qnx/` and are not edited by hand.
