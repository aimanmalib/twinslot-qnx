/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-agent: the A/B installer process on QNX. Started by ts-launch.
 *
 *   ts-agent --dev DIR --client FILE --boot FILE --scenario DIR [--resume]
 *            [--hold-at K]
 *
 * All install and roll-back decisions are src/core/install.c
 * (ts_install_update / ts_install_resume). This process adds two QNX hooks:
 *   trial  : MsgSend to ts-launch (name_open TSQ_LAUNCH_NAME) "boot this
 *            image on trial"; ts-launch answers healthy or failed
 *   log    : on "pending" and "switch" it announces the new slot to
 *            ts-slotd by writing /dev/twinslot/pending or /active, which only
 *            this pid may open for writing
 * --hold-at K is for the crash-cut run (scripts/qnx-crashcut.sh): at crash
 * point K (include/twinslot/crash.h) this process logs a "hold" event with its
 * pid and stops itself (SIGSTOP); the run script then sends `kill -9` from
 * outside, or kills another process and lets this one continue (SIGCONT).
 * Exit codes are ts-run's (src/core/runconf.c ts_outcome_exit).
 */
#if defined(__QNX__)

#include "tsq.h"
#include "twinslot/crash.h"
#include "twinslot/runconf.h"

#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <time.h>
#include <unistd.h>

struct agent {
    const char *dev;
    int launch;                       /* connection to ts-launch */
    const struct ts_trial_policy *p;  /* boot.conf: retry ticks and tick length */
};

/* ts-launch names this pid to ts-slotd right after spawning it; until that
 * lands a write open is refused, so retry for up to trial_max_ticks ticks. */
static int announce(const struct agent *ag, const char *path, const char *text)
{
    for (int64_t i = 0; i < ag->p->max_ticks; i++) {
        if (tsq_dev_write(path, text) == 0) {
            return 0;
        }
        if (errno != EACCES) {
            break;
        }
        struct timespec ts = {(time_t)(ag->p->tick_msec / 1000), (long)(ag->p->tick_msec % 1000) * 1000000L};
        nanosleep(&ts, NULL);
    }
    tsq_event("announce-failed", "ts-agent", "\"file\":\"%s\",\"error\":\"%s\"", path, strerror(errno));
    return -1;
}

/* Crash point hook (--hold-at): stop here until killed or continued. */
static void on_point(int k, const char *step, const char *what, void *ctx)
{
    if (k != *(const int *)ctx) {
        return;
    }
    tsq_event("hold", "ts-agent", "\"pid\":%d,\"k\":%d,\"step\":\"%s\",\"what\":\"%s\"", (int)getpid(), k, step,
              what);
    raise(SIGSTOP);
    tsq_event("continue", "ts-agent", "\"pid\":%d,\"k\":%d", (int)getpid(), k);
}

static void on_log(void *ctx, const char *step, const char *detail)
{
    struct agent *ag = ctx;
    struct ts_state st;
    char err[200], one[8];
    printf("{\"event\":\"step\",\"role\":\"ts-agent\",\"step\":\"%s\",\"detail\":\"", step);
    ts_json_puts(detail);
    printf("\"}\n");
    fflush(stdout);
    if ((strcmp(step, "pending") != 0 && strcmp(step, "switch") != 0) ||
        ts_state_load(ag->dev, &st, err, sizeof err) != 0) {
        return;
    }
    if (strcmp(step, "pending") == 0) {
        snprintf(one, sizeof one, "%c\n", st.pending);
        announce(ag, TSQ_DEV_PENDING, one);
    } else {
        snprintf(one, sizeof one, "%c\n", st.active);
        announce(ag, TSQ_DEV_ACTIVE, one);
        announce(ag, TSQ_DEV_PENDING, "none\n");
    }
}

static int on_trial(void *ctx, const char *path, const struct ts_image *img)
{
    struct agent *ag = ctx;
    struct tsq_trial_msg m;
    struct tsq_trial_reply r;
    memset(&m, 0, sizeof m);
    memset(&r, 0, sizeof r);
    m.type = TSQ_MSG_TRIAL;
    if (snprintf(m.path, sizeof m.path, "%s", path) >= (int)sizeof m.path) {
        return 0;
    }
    tsq_event("trial-request", "ts-agent", "\"version\":%lld", (long long)img->version);
    if (MsgSend(ag->launch, &m, sizeof m, &r, sizeof r) == -1) {
        tsq_event("trial-error", "ts-agent", "\"error\":\"%s\"", strerror(errno));
        return 0;
    }
    return r.healthy == 1;
}

int main(int argc, char **argv)
{
    static struct ts_runconf rc;
    struct ts_conf opt;
    struct ts_install_args a;
    struct ts_install_result res;
    struct agent ag;
    char err[256];
    int resume = 0;
    static int hold_at;
    memset(&opt, 0, sizeof opt);
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--resume") == 0) {
            resume = 1;
        } else if (strncmp(argv[i], "--", 2) == 0 && i + 1 < argc && ts_conf_set(&opt, argv[i] + 2, argv[i + 1]) == 0) {
            i++;
        } else {
            fprintf(stderr, "usage: ts-agent --dev DIR --client FILE --boot FILE --scenario DIR [--resume] [--hold-at K]\n");
            return 2;
        }
    }
    memset(&a, 0, sizeof a);
    ag.dev = ts_conf_get(&opt, "dev");
    if (ag.dev == NULL || ts_runconf_load(&rc, &a, ts_conf_get(&opt, "client"), ts_conf_get(&opt, "boot"),
                                          ts_conf_get(&opt, "scenario"), 1, err, sizeof err) != 0) {
        fprintf(stderr, "ts-agent: %s\n", ag.dev == NULL ? "--dev is required" : err);
        return 2;
    }
    if (ts_conf_get(&opt, "hold-at") != NULL) {
        int64_t k;
        if (ts_conf_int(&opt, "hold-at", 1, 1000000, &k) != 0) {
            fprintf(stderr, "ts-agent: --hold-at is a crash point number from 1\n");
            return 2;
        }
        hold_at = (int)k;
        ts_crash_set(on_point, &hold_at);
    }
    if ((ag.launch = name_open(TSQ_LAUNCH_NAME, 0)) == -1) {
        fprintf(stderr, "ts-agent: name_open %s: %s\n", TSQ_LAUNCH_NAME, strerror(errno));
        return 2;
    }
    a.dev = ag.dev;
    ag.p = &rc.trial;
    a.trial = on_trial;
    a.log = on_log;
    a.ctx = &ag;
    tsq_event("start", "ts-agent", "\"pid\":%d,\"resume\":%s", (int)getpid(), resume ? "true" : "false");
    enum ts_outcome o = resume ? ts_install_resume(&a, &res) : ts_install_update(&a, &res);
    tsq_event("result", "ts-agent", "\"outcome\":\"%s\"", ts_outcome_name(o));
    name_close(ag.launch);
    return ts_outcome_exit(o);
}

#else
#include <stdio.h>
int main(void)
{
    fprintf(stderr, "ts-agent runs on QNX 8.0 only (make qnx on the target)\n");
    return 2;
}
#endif /* __QNX__ */
