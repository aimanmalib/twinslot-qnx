# src/qnx — QNX 8.0 process layer

Code in this folder is built only on a QNX 8.0 target (`make qnx`, native clang) and every `.c`
file is wrapped in `#if defined(__QNX__)`. It calls the portable core in `src/core/`; the update
check, the installer state machine and the trial verdict are never duplicated here.
Design and limits: [docs/decisions/0005](../../docs/decisions/0005-qnx-process-map.md).

| File | Process | QNX calls |
|---|---|---|
| `ts-launch.c` | supervisor, trial boot judge's eyes and ears | `procmgr_ability`, `name_attach`, `MsgReceive`, `MsgReply`, `timer_create`, `posix_spawn`, `devctl` |
| `ts-slotd.c` | resource manager for `/dev/twinslot/{status,active,pending}` | `resmgr_attach`, `iofunc_open_default`, `resmgr_msgread` |
| `ts-agent.c` | installer (`ts_install_update`, `ts_install_resume`) | `name_open`, `MsgSend` |
| `ts-vehicle-app.c` | demo application in the active slot | `name_open`, `MsgSendPulse` |
| `tsq.h`, `tsq.c` | shared names, message layout, ability lock | |

On the host, `make qnx-syntax` compile-checks these files against `tests/qnx_shim/`. That
checks our own C, not the QNX API.
