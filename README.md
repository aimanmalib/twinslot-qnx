# twinslot-qnx

> **Educational prototype — not production automotive software.** Test keys only. Uptane-style, not a conformant implementation.

twinslot-qnx is an over-the-air (OTA) software update client for a car computer running QNX 8.0.
It is being built in small steps. This page grows with it.

## What I am building

A car is updated like a phone now. If an update is fake, old, half-written or broken, the car may
not start. twinslot is a small client that shows three things on a real QNX 8.0 target:

1. **Six update attacks refused.** Metadata in the style of the Uptane threat model (two
   repositories, several signing keys per role, versions, expiry, hashes and lengths). Fake
   software, rollback, freeze, mix-and-match, endless data and a single stolen key are all
   rejected.
2. **Two slots, A and B.** The new version goes into the inactive slot. The installer is killed
   with `kill -9` at every one of its steps, and the system still has either the old version or
   the complete new one — never a half.
3. **Automatic recovery.** A new version that crashes during its trial boot is caught by a QNX
   supervisor, and the old slot comes back.

An "AI attacker" generates new broken update packages to try to get past the verifier.

## Status

| Part | State |
|---|---|
| Build skeleton, vendored crypto, RFC 8032 Ed25519 tests on the host | done |
| Metadata verifier and attack scenarios | next |
| A/B installer with kill-at-every-step test | planned |
| QNX process layer and runs on a QNX 8.0 target | planned |

## Build and test on a host

Needs `gcc`, GNU `make` and Python 3.

```sh
make host                          # portable core + C test drivers
bash scripts/gerbang-ujian.sh      # the local quality gate: build + unittest
```

The QNX build (`make qnx`) runs natively on a QNX 8.0 target with its own clang. CI runs host
tests only; no QNX software is used in CI.

## Cryptography

I do not write crypto primitives. Ed25519 and SHA-256 come from the platform OpenSSL 3
library (`libcrypto`), on the Linux host and on the QNX 8.0 target alike. One file,
`src/core/crypto.c`, talks to it; everything else calls that facade. JSON parsing comes from
[jsmn](https://github.com/zserge/jsmn) 1.1.0, vendored unchanged in `third_party/vendor/jsmn/`.
If a target's OpenSSL ever lacks Ed25519, `make host CRYPTO=monocypher` fetches Monocypher 4.0.2
at build time and checks every file against a pinned checksum; nothing from it is committed.
Pins are in `third_party/VERSIONS`, licences in `THIRD_PARTY.md`.

## Licence

Apache-2.0 (see `LICENSE` and `NOTICE`). Design decisions are in `docs/decisions/`.
