/* SPDX-License-Identifier: Apache-2.0 */
/*
 * The trial boot judge, kept portable so the host tests it. On QNX the
 * supervisor (src/qnx/ts-launch.c) feeds it the heartbeat pulses of the
 * application it started from the new slot and the ticks of its own timer;
 * this file alone decides "healthy" or "failed". Policy: config/boot.conf.
 *
 * Also here: what a demo vehicle application image asks its process to do,
 * so the same signed image drives the demo on the host and on the target.
 */
#ifndef TWINSLOT_TRIAL_H
#define TWINSLOT_TRIAL_H

#include <stddef.h>
#include <stdint.h>

struct ts_conf;

struct ts_trial_policy {
    int64_t beats_needed; /* heartbeats the new application must send */
    int64_t max_ticks;    /* supervisor ticks it gets to send them */
    int64_t tick_msec;    /* length of one tick (QNX timer period) */
};

/* Read heartbeats_needed, trial_max_ticks and tick_msec from boot.conf.
 * Returns 0, or -1 when a key is missing or out of range. */
int ts_trial_policy_load(const struct ts_conf *c, struct ts_trial_policy *p);

enum ts_trial_state { TS_TRIAL_RUNNING, TS_TRIAL_HEALTHY, TS_TRIAL_FAILED };

struct ts_trial {
    struct ts_trial_policy p;
    int64_t beats, ticks;
    enum ts_trial_state state;
    char why[80];
};

void ts_trial_start(struct ts_trial *t, const struct ts_trial_policy *p);
/* One heartbeat from the application on trial. */
enum ts_trial_state ts_trial_beat(struct ts_trial *t);
/* One supervisor tick passed. */
enum ts_trial_state ts_trial_tick(struct ts_trial *t);
/* The application reported a fault or its process ended. */
enum ts_trial_state ts_trial_fault(struct ts_trial *t, const char *why);
/* Once decided, the state never changes again. */
const char *ts_trial_state_name(enum ts_trial_state s);

/* Demo application behaviour named in its image text by an optional line
 * "behaviour = healthy|crash|silent" (default healthy). */
enum ts_app_mode { TS_APP_HEALTHY, TS_APP_CRASH, TS_APP_SILENT };

/* Parse image text: the "version N" it states and its behaviour.
 * Returns 0, or -1 when no version is stated or the behaviour is unknown. */
int ts_app_parse(const char *text, size_t len, int64_t *version, enum ts_app_mode *mode);
const char *ts_app_mode_name(enum ts_app_mode m);

#endif
