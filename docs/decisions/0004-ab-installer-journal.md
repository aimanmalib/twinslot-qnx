# 0004 A/B installer, step journal and the crash-cut test

Status: accepted.

## Context

An update that is cut halfway must never leave the car without a whole version. A cut can come
at any moment: `kill -9`, a crash, a power loss. I want to prove recovery at every point, not
argue it, so the installer must be testable by killing it at each point in turn on a host, and
later on the QNX target (T5).

## Decision

1. **Two slots, one switch.** The device folder holds `slots/a/`, `slots/b/` and one `state`
   file. `state` names the active slot and image (name, version, length, SHA-256), the slot on
   trial if any, the trial boots used, and the last version that failed its trial. Only the
   installer writes the spare slot; the running slot is never touched during an install.
2. **Whole-file writes only.** `state`, `journal` and the trusted metadata are always replaced
   with `ts_write_atomic`: write `name.tmp`, `fsync`, `rename` over the old file, `fsync` the
   folder. `rename` within one folder is atomic in POSIX, so a reader sees the old file or the new
   one, never a mix. Both files end with an `end = ...` marker and every field is required, so a
   torn file is refused instead of guessed at.
3. **Eleven numbered steps** (`include/twinslot/install.h`): check, journal, clear the spare slot,
   copy to `<name>.part`, re-hash the copy against the signed length and SHA-256, rename into
   place, store the metadata as trusted, mark pending, trial boot, switch, close the journal.
   The journal records the last durable step (2, 3, 6 or 7) and the update it is about.
4. **Recovery rule.** Before step 8 the state is untouched, so `ts_install_resume` redoes the work
   from step 3; work after step 6 is kept only when the placed image still hashes correctly.
   From step 8 the state file decides: a pending slot gets its trial again. Storing the trusted
   metadata is idempotent, because the update check accepts the same versions again.
5. **Trial policy in `config/boot.conf`.** A trial that a cut interrupts counts as one boot;
   after `trial_boots` the update is rolled back. A trial whose application reports a fault rolls
   back at once. A rolled-back version is not installed again (`failed_version`).
6. **Crash points.** The core calls `ts_crash_point(step, what)` at each place a cut matters
   (between the temporary write and the rename of every whole-file write, halfway through the
   copy, after each step). It does nothing unless a harness registers a hook. `ts-run --kill-at K`
   raises `SIGKILL` at point K. The points are counted, not listed by hand, so a new write is cut
   by the test automatically.
7. **The test proves itself.** `scripts/crashcut.sh` kills at every point for a healthy and a
   faulty trial, resumes, and checks the device. A sabotage build
   (`make host-sabotage`, `TS_TEST_SABOTAGE_DIRECT_WRITE`) overwrites files in place instead of
   renaming; the test suite requires that build to fail some points. The define exists only in
   that test build directory.

## Why not other ways

- **Copy-on-write file system or a bootloader slot flag.** The real thing on a production ECU,
  but it needs a QNX image change and root, which this demo does not do on a shared lab target.
  The slot folders and the state file play the same role in user space.
- **Write-ahead log of every byte.** Not needed: the spare slot can always be rewritten from the
  signed image, so only the decisions need to be durable.

## Consequences

- The host report `results/host/crashcut.md` is generated and checked by a test to be current.
- The QNX layer (T3) calls `ts_install_update`, `ts_install_resume` and supplies the trial hook;
  it adds no install logic of its own.
- A kill is not a power loss. On the host the page cache survives a kill, so the test proves the
  ordering and the recovery rule; the `fsync` calls are there for power loss, which no test here
  simulates.
