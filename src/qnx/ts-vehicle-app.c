/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-vehicle-app: the demo application that runs from the active slot.
 *
 *   ts-vehicle-app IMAGE TICK_MSEC
 *
 * IMAGE is the signed application image in the slot (a short text file in
 * the demo). Its "behaviour" line, parsed by src/core/trial.c, decides what
 * this process does: healthy = a heartbeat pulse to ts-launch every tick;
 * crash = one heartbeat, then a fault pulse and abort(); silent = never a
 * heartbeat. It runs until ts-launch stops it.
 */
#if defined(__QNX__)

#include "tsq.h"
#include "twinslot/trial.h"
#include "twinslot/util.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/dispatch.h>
#include <time.h>
#include <unistd.h>

static void nap(long msec)
{
    struct timespec ts = {msec / 1000, (msec % 1000) * 1000000L};
    nanosleep(&ts, NULL);
}

int main(int argc, char **argv)
{
    char *text;
    size_t len;
    int64_t version, tick;
    enum ts_app_mode mode;
    if (argc != 3 || ts_parse_int(argv[2], strlen(argv[2]), &tick) != 0 || tick < 1) {
        fprintf(stderr, "usage: ts-vehicle-app IMAGE TICK_MSEC\n");
        return 2;
    }
    if (ts_read_capped(argv[1], 4096, &text, &len) != TS_READ_OK || ts_app_parse(text, len, &version, &mode) != 0) {
        fprintf(stderr, "ts-vehicle-app: %s is not a demo application image\n", argv[1]);
        return 2;
    }
    free(text);
    int coid = name_open(TSQ_LAUNCH_NAME, 0);
    if (coid == -1) {
        fprintf(stderr, "ts-vehicle-app: name_open %s: %s\n", TSQ_LAUNCH_NAME, strerror(errno));
        return 2;
    }
    const int me = (int)getpid();
    tsq_event("app", "ts-vehicle-app", "\"pid\":%d,\"version\":%lld,\"behaviour\":\"%s\"", me,
              (long long)version, ts_app_mode_name(mode));
    for (long n = 0;; n++) {
        if (mode != TS_APP_SILENT && MsgSendPulse(coid, -1, TSQ_PULSE_BEAT, me) == -1) {
            return 0; /* the supervisor is gone: stop with it */
        }
        if (mode == TS_APP_CRASH && n == 0) {
            MsgSendPulse(coid, -1, TSQ_PULSE_FAULT, me);
            abort();
        }
        nap((long)tick);
    }
}

#else
#include <stdio.h>
int main(void)
{
    fprintf(stderr, "ts-vehicle-app runs on QNX 8.0 only (make qnx on the target)\n");
    return 2;
}
#endif /* __QNX__ */
