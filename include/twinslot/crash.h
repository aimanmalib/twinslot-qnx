/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Crash points: named places in the installer where a power cut or a
 * `kill -9` could stop the process. The core calls ts_crash_point() at each
 * one; it does nothing unless a harness registered a hook. The host harness
 * (src/host/ts-run.c) and the QNX crash-cut runner use the hook to kill the
 * process at point k, then restart it and check that it recovers.
 * Points are numbered 1, 2, 3 ... in the order one install reaches them.
 */
#ifndef TWINSLOT_CRASH_H
#define TWINSLOT_CRASH_H

typedef void (*ts_crash_fn)(int k, const char *step, const char *what, void *ctx);

/* Register the hook (NULL to remove it) and restart the count at 0. */
void ts_crash_set(ts_crash_fn fn, void *ctx);

/* Count one point and call the hook with its number. */
void ts_crash_point(const char *step, const char *what);

/* Points counted since the last ts_crash_set. */
int ts_crash_count(void);

#endif
