# Contributing

Thank you for looking. twinslot-qnx is an educational prototype built for the QNX Global Hackathon 2026, so the scope stays small on purpose.

## Before you open a pull request

1. Build and test on a host: `make host && make check`. The local gate is `bash scripts/gerbang-ujian.sh`; it must pass.
2. Own code is C11 and builds with `-Wall -Wextra -Werror`. Every new source file starts with `SPDX-License-Identifier: Apache-2.0` and stays under 400 lines.
3. The portable core (`src/core/`) never reads the wall clock; time is passed in as a parameter. QNX-only code lives in `src/qnx/` behind `#if defined(__QNX__)`.
4. Do not add crypto primitives. All crypto goes through `src/core/crypto.c`.
5. Do not add timing or performance numbers for QNX software to the repository.
6. A bug fix comes with a test that fails on the old code.

## Decisions

Design decisions are short records in `docs/decisions/`. If your change reverses one, add a new record that says which one it replaces.

## Licence

By contributing you agree that your work is licensed under Apache-2.0, the licence of this repository.
