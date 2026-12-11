# src/qnx — QNX 8.0 process layer

Code in this folder is built only on a QNX 8.0 target (`make qnx`, native clang) and every
`.c` file is wrapped in `#if defined(__QNX__)`. It calls the portable core in `src/core/`;
verification and the installer state machine are never duplicated here.

Planned processes: `ts-slotd` (resource manager for slot state), `ts-agent` (installer),
`ts-launch` (supervisor for the trial boot). Nothing is here yet.
