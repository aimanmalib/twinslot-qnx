/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Test driver for the trial boot judge and the demo image parser
 * (src/core/trial.c). Driven by tests/test_qnx_layer.py.
 *   test_trial policy <boot.conf>          prints "beats N ticks M tick_msec T"
 *   test_trial run <beats> <ticks> <events>
 *       events: b = heartbeat, t = tick, f = fault; prints the state after
 *       each event, then "final <state> beats N ticks M"
 *   test_trial app <image-file>            prints "version N behaviour B" or "invalid"
 * Exit 0 unless the arguments or the config are unusable (then 1).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "twinslot/trial.h"
#include "twinslot/util.h"

static int num(const char *s, int64_t *out)
{
    return ts_parse_int(s, strlen(s), out);
}

int main(int argc, char **argv)
{
    if (argc == 3 && strcmp(argv[1], "policy") == 0) {
        struct ts_conf c;
        struct ts_trial_policy p;
        char err[256];
        if (ts_conf_load(&c, argv[2], err, sizeof err) != 0 || ts_trial_policy_load(&c, &p) != 0) {
            printf("invalid\n");
            return 1;
        }
        printf("beats %lld ticks %lld tick_msec %lld\n", (long long)p.beats_needed, (long long)p.max_ticks,
               (long long)p.tick_msec);
        return 0;
    }
    if (argc == 5 && strcmp(argv[1], "run") == 0) {
        struct ts_trial_policy p = {0, 0, 1};
        struct ts_trial t;
        if (num(argv[2], &p.beats_needed) != 0 || num(argv[3], &p.max_ticks) != 0) {
            return 1;
        }
        ts_trial_start(&t, &p);
        for (const char *e = argv[4]; *e; e++) {
            enum ts_trial_state s = *e == 'b' ? ts_trial_beat(&t)
                                  : *e == 't' ? ts_trial_tick(&t)
                                              : ts_trial_fault(&t, "test fault");
            printf("%c %s\n", *e, ts_trial_state_name(s));
        }
        printf("final %s beats %lld ticks %lld\n", ts_trial_state_name(t.state), (long long)t.beats,
               (long long)t.ticks);
        return 0;
    }
    if (argc == 3 && strcmp(argv[1], "app") == 0) {
        char *text;
        size_t len;
        int64_t version;
        enum ts_app_mode mode;
        if (ts_read_capped(argv[2], 4096, &text, &len) != TS_READ_OK) {
            return 1;
        }
        if (ts_app_parse(text, len, &version, &mode) != 0) {
            printf("invalid\n");
        } else {
            printf("version %lld behaviour %s\n", (long long)version, ts_app_mode_name(mode));
        }
        free(text);
        return 0;
    }
    fprintf(stderr, "usage: see the comment at the top of tests/c/test_trial.c\n");
    return 1;
}
