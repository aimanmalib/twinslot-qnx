/* SPDX-License-Identifier: Apache-2.0 */
/* Trial boot judge and demo image behaviour; see include/twinslot/trial.h. */
#include "twinslot/trial.h"
#include "twinslot/util.h"

#include <stdio.h>
#include <string.h>

int ts_trial_policy_load(const struct ts_conf *c, struct ts_trial_policy *p)
{
    if (ts_conf_int(c, "heartbeats_needed", 1, 1000, &p->beats_needed) != 0 ||
        ts_conf_int(c, "trial_max_ticks", 1, 100000, &p->max_ticks) != 0 ||
        ts_conf_int(c, "tick_msec", 1, 60000, &p->tick_msec) != 0) {
        return -1;
    }
    /* The application needs at least one tick per heartbeat. */
    return p->max_ticks >= p->beats_needed ? 0 : -1;
}

void ts_trial_start(struct ts_trial *t, const struct ts_trial_policy *p)
{
    memset(t, 0, sizeof *t);
    t->p = *p;
    t->state = TS_TRIAL_RUNNING;
    snprintf(t->why, sizeof t->why, "waiting for %lld heartbeats", (long long)p->beats_needed);
}

enum ts_trial_state ts_trial_beat(struct ts_trial *t)
{
    if (t->state == TS_TRIAL_RUNNING && ++t->beats >= t->p.beats_needed) {
        t->state = TS_TRIAL_HEALTHY;
        snprintf(t->why, sizeof t->why, "%lld heartbeats within %lld ticks", (long long)t->beats,
                 (long long)t->ticks);
    }
    return t->state;
}

enum ts_trial_state ts_trial_tick(struct ts_trial *t)
{
    if (t->state == TS_TRIAL_RUNNING && ++t->ticks >= t->p.max_ticks) {
        t->state = TS_TRIAL_FAILED;
        snprintf(t->why, sizeof t->why, "silent: %lld of %lld heartbeats in %lld ticks",
                 (long long)t->beats, (long long)t->p.beats_needed, (long long)t->ticks);
    }
    return t->state;
}

enum ts_trial_state ts_trial_fault(struct ts_trial *t, const char *why)
{
    if (t->state == TS_TRIAL_RUNNING) {
        t->state = TS_TRIAL_FAILED;
        snprintf(t->why, sizeof t->why, "%s", why);
    }
    return t->state;
}

const char *ts_trial_state_name(enum ts_trial_state s)
{
    static const char *names[] = {"running", "healthy", "failed"};
    return names[s];
}

static const char *MODES[] = {"healthy", "crash", "silent"};

const char *ts_app_mode_name(enum ts_app_mode m)
{
    return MODES[m];
}

/* Value after "key = " on a line of its own, or NULL. */
static const char *line_value(const char *text, size_t len, const char *key, size_t *vlen)
{
    size_t klen = strlen(key);
    for (size_t i = 0; i < len;) {
        size_t end = i;
        while (end < len && text[end] != '\n') {
            end++;
        }
        const char *l = text + i;
        size_t n = end - i;
        if (n > klen + 3 && memcmp(l, key, klen) == 0 && memcmp(l + klen, " = ", 3) == 0) {
            *vlen = n - klen - 3;
            return l + klen + 3;
        }
        i = end + 1;
    }
    return NULL;
}

int ts_app_parse(const char *text, size_t len, int64_t *version, enum ts_app_mode *mode)
{
    static const char tag[] = "version ";
    const char *v = NULL;
    for (size_t i = 0; i + sizeof tag - 1 < len; i++) {
        if (memcmp(text + i, tag, sizeof tag - 1) == 0) {
            v = text + i + sizeof tag - 1;
            break;
        }
    }
    if (v == NULL) {
        return -1;
    }
    size_t n = 0;
    while (v + n < text + len && v[n] >= '0' && v[n] <= '9') {
        n++;
    }
    if (ts_parse_int(v, n, version) != 0) {
        return -1;
    }
    size_t blen;
    const char *b = line_value(text, len, "behaviour", &blen);
    *mode = TS_APP_HEALTHY;
    if (b == NULL) {
        return 0;
    }
    for (int m = TS_APP_HEALTHY; m <= TS_APP_SILENT; m++) {
        if (strlen(MODES[m]) == blen && memcmp(b, MODES[m], blen) == 0) {
            *mode = (enum ts_app_mode)m;
            return 0;
        }
    }
    return -1;
}
