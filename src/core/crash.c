/* SPDX-License-Identifier: Apache-2.0 */
/* Crash points; see include/twinslot/crash.h. */
#include "twinslot/crash.h"

#include <stddef.h>

static ts_crash_fn hook;
static void *hook_ctx;
static int count;

void ts_crash_set(ts_crash_fn fn, void *ctx)
{
    hook = fn;
    hook_ctx = ctx;
    count = 0;
}

void ts_crash_point(const char *step, const char *what)
{
    count++;
    if (hook != NULL) {
        hook(count, step, what, hook_ctx);
    }
}

int ts_crash_count(void)
{
    return count;
}
