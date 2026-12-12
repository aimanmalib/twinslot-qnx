# 0005 QNX process map, abilities and the trial boot supervisor

Status: accepted. The code is written; its first native build and run on a QNX 8.0 target is the
next step (T4), and anything that build finds is fixed there.

## Context

The portable core (`src/core/`) already verifies updates (0003) and installs them with a journal
that survives a cut at any point (0004). On QNX I want the parts around it to use what the OS is
good at: separate processes with the least rights they need, a resource manager as the only door
to the slot state, and a supervisor that judges a new version by its heartbeat pulses. The core
must stay the only place where decisions are made, so the QNX layer cannot drift from what the
host tests prove.

## Decision

1. **Four processes, one decision maker.** Every file in `src/qnx/` is wrapped in
   `#if defined(__QNX__)` and builds natively on the target (`make qnx`).
   - `ts-launch` is the supervisor. It is started with `sudo -n`, calls `procmgr_ability` once to
     keep `PATHSPACE` for the non-root domain, deny `SETUID`, `SPAWN_SETUID`, `IO`, `INTERRUPT`
     and `MEM_PHYS`, mark all of it inherited and locked, and then switches to the uid and gid of
     the user who ran sudo. Nothing in the run keeps root, and no child can take it back.
   - `ts-slotd` is a resource manager (`resmgr_attach`) for `/dev/twinslot/status`, `active` and
     `pending`.
   - `ts-agent` is the installer: it calls `ts_install_update` or `ts_install_resume` from
     `src/core/install.c` and adds two hooks, nothing more.
   - `ts-vehicle-app` is the demo application in the active slot.
2. **The state file stays the switch; ts-slotd is the door.** The durable state is still the
   crash-safe `state` file the core writes (0004). `ts-slotd` serves it read-only to everyone.
   Its `io_open` refuses a write open of `active` or `pending` with `EACCES` unless the client is
   the one pid `ts-launch` named through `devctl` (and only the parent of `ts-slotd` may name it).
   Even that writer is not trusted: `io_write` re-reads the state file and answers `EINVAL` when
   the announced slot is not what the file says. This gives the demo a visible refusal for any
   other process, which T4 records.
3. **The trial boot is judged by the core, fed by QNX pulses.** When the installer reaches its
   trial step it sends a `TRIAL` message to `ts-launch` (`name_open` of `twinslot-launch`, then
   `MsgSend`). `ts-launch` stops the running application, starts the image on trial with
   `posix_spawn`, and feeds `src/core/trial.c` with the application's `BEAT` and `FAULT` pulses
   (`MsgSendPulse`), its exit, and its own timer ticks (`timer_create` with a pulse event). The
   reply to the installer is the core's verdict. The policy (heartbeats needed, ticks allowed,
   tick length) is in `config/boot.conf`.
4. **The demo image says how it behaves.** An image may carry a line
   `behaviour = healthy|crash|silent` (default healthy), parsed by `src/core/trial.c`. The same
   signed bytes drive the host tests and the target, so a "bad v2" release is a correctly signed
   update whose application fails its trial, and the rollback is the core's.
5. **After the installer ends, the active slot runs.** Whether `ts-agent` finished or was killed
   by a crash-cut run, `ts-launch` reads the state file and leaves running the application of the
   slot it names active. It then stops every pid it started (by pid, never by name) and exits
   with the installer's exit code, or 6 when the installer was killed.
6. **Host checks.** `make qnx-syntax` compiles `src/qnx/` on the host against
   `tests/qnx_shim/`, a small stand-in written from the function reference. It catches our own C
   mistakes; it proves nothing about the real QNX API. `tests/test_qnx_layer.py` also checks that
   the layer calls the core instead of copying it.

## Not done here

- No partitions or mounts: slots are folders inside the lab working folder, as in 0004.
- All processes run as the same user after the switch, so plain file permissions do not keep
  another process of that user away from the state file itself. A vehicle build would give the
  state folder to a dedicated user. The resource manager rule above is what this prototype shows.
- No network: the update repository is a folder copied to the target.

## Rollback of this decision

Remove `src/qnx/` and the `qnx-syntax` target; the host build and every host test do not depend
on them.
