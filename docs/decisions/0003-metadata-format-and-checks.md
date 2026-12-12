# 0003 Metadata format and the update check

Status: accepted.

## Context

twinslot has to refuse a bad update before a single byte reaches the inactive slot. The Uptane
threat model lists the attacks I want to show: arbitrary software, rollback, freeze, mix-and-match,
endless data and a partial key compromise. Uptane and TUF describe the metadata that defeats them.
I need a subset that a small C11 client can check on a QNX target, that a test can drive on a
host, and that a reader can follow in one sitting. This is **Uptane-style, not a conformant
implementation**.

## Decision

1. **Two repositories, four roles each.** A Director (what this ECU should run) and an Image
   repository (every signed release). Each has `root`, `timestamp`, `snapshot` and `targets`.
   The client checks the Director first, then the Image repository, the same way.
2. **File shape.** `{"signed":{...},"signatures":[{"signer":"<key id>","sig":"<hex>"}]}`.
   The signature covers the exact bytes of the `signed` object as stored in the file. There is no
   canonical JSON step, so publisher and client cannot disagree about what was signed.
   Key id = SHA-256 of the raw Ed25519 public key; the parser refuses a root whose ids do not match
   their keys, so one key cannot be counted twice under two names.
3. **Strict parser** (`src/core/meta.c`, jsmn underneath). Unknown or repeated fields, escapes in
   strings, signs, fractions or leading zeros in numbers, a second document or trailing bytes:
   all malformed. Target names are plain file names (`[A-Za-z0-9._-]`, not `.` or `..`).
4. **Order of checks** (`src/core/verify.c`), per repository:
   - root: follow `<v>.root.json` while it exists, up to `max_root_rotations`; each new root must be
     signed by the quorum of the old root keys and of its own keys; the final root must not be expired;
   - timestamp, then snapshot, then targets: the file must have the exact length and SHA-256 its
     parent names, the right `_type`, a quorum of distinct keys listed for that role, the version its
     parent names, a version not lower than the trusted copy, and an expiry after `now`.
   Then the Director target for this ECU must equal the Image target (name, version, length,
   SHA-256), be newer than the installed version, and the image file is streamed through SHA-256
   and never read past its declared length plus one byte.
5. **Named reasons.** Every refusal has one name (`ts_reason_name`). The six attack scenarios end on
   six different names: `target-hash-mismatch`, `rollback`, `expired`, `snapshot-mismatch`,
   `length-exceeded`, `signature-quorum`.
6. **Injected clock.** `expires` is whole Unix seconds and the caller passes `now`. The portable core
   never reads a clock; a test enforces it. On the target the agent will pass its own clock.
7. **Trusted state.** `<trusted>/{director,image}/{root,timestamp,snapshot,targets}.json`. Only an
   accepted check (or "no update") with `--commit` replaces them, file by file through write, fsync,
   rename. A refused update leaves them untouched (tested).
8. **Values in files.** Client limits in `config/client.conf`; release values, key counts and
   quorums, lifetimes and the publish clock in `config/release.conf`.
9. **Test keys anyone can rebuild.** `tools/ts-repo` derives every key from a public label
   (`SHA-256("twinslot TEST KEY, do not use in a vehicle: " + label)`). No private key is committed,
   the scenarios rebuild byte for byte (tested), and nobody can mistake these keys for real ones.

## Not implemented (on purpose)

- Delegated targets roles, hashed bins, consistent snapshots by file name, multiple hash algorithms.
- ECU version reports and the Director's per-vehicle session; one ECU id is passed in.
- Resetting trusted timestamp and snapshot after a root rotation that changes their keys.
- Time server, encrypted images, partial verification for weak ECUs.

## Consequences

- `scripts/make-attacks.sh` builds the seven scenarios in `scenarios/attacks/` from the config;
  `scripts/run-attacks.sh` runs them and exits 0 only when every verdict matches.
- The same `ts-verify` and scenarios build natively on the QNX target, so the target run checks the
  same bytes as the host run.
- Rollback: revert the commit. Nothing outside this repository depends on the format yet.
