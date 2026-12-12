/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-launch: supervisor for one update run on QNX (docs/decisions/0005).
 *
 *   sudo -n ts-launch --bin DIR --dev DIR --client FILE --boot FILE
 *                     --scenario DIR [--resume] [--hold-at K]
 *
 * 1. procmgr_ability: keep PATHSPACE, deny the rest it does not need, lock,
 *    switch to the sudo caller's uid (tsq_lock_and_drop). Nothing runs as root.
 * 2. name_attach TSQ_LAUNCH_NAME; a timer delivers a TICK pulse every
 *    tick_msec (config/boot.conf).
 * 3. posix_spawn ts-slotd, the application of the active slot, ts-agent; name
 *    ts-agent as the only writer of /dev/twinslot/{active,pending} (devctl).
 * 4. Serve: a TRIAL message from ts-agent stops the running application and
 *    starts the image on trial; its BEAT and FAULT pulses, its exit and the
 *    ticks go to src/core/trial.c, whose verdict is the reply.
 * 5. When ts-agent ends (done, or killed by a crash-cut run) the application
 *    of whatever slot the state file names active is the one left running;
 *    then every pid this run started is stopped and ts-launch exits with
 *    ts-agent's exit code (6 when ts-agent was killed).
 * --hold-at K is passed on to ts-agent (crash-cut run, see src/qnx/ts-agent.c).
 */
#if defined(__QNX__)

#include "tsq.h"
#include "twinslot/slots.h"
#include "twinslot/trial.h"
#include "twinslot/util.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct launch {
    struct ts_conf opt, boot;
    const char *bin, *dev;
    struct ts_trial_policy p;
    name_attach_t *att;
    pid_t slotd, agent, app;
    char app_path[1024];
    int agent_done, agent_exit;
    int trial_on;
    struct ts_trial trial;
    int trial_rcvid;
};

static struct launch L;

static void nap_tick(void)
{
    struct timespec ts = {(time_t)(L.p.tick_msec / 1000), (long)(L.p.tick_msec % 1000) * 1000000L};
    nanosleep(&ts, NULL);
}

static void stop(pid_t *pid, const char *role)
{
    if (*pid > 0) {
        kill(*pid, SIGKILL);
        waitpid(*pid, NULL, 0);
        tsq_event("stop", role, "\"pid\":%d", (int)*pid);
        *pid = -1;
    }
}

static int start_app(const char *image)
{
    char exe[1024], tick[24];
    snprintf(tick, sizeof tick, "%lld", (long long)L.p.tick_msec);
    if (ts_path(exe, sizeof exe, "%s/ts-vehicle-app", L.bin) != 0) {
        return -1;
    }
    char *argv[] = {exe, (char *)image, tick, NULL};
    stop(&L.app, "ts-vehicle-app");
    if ((L.app = tsq_spawn(exe, argv)) < 0) {
        return -1;
    }
    snprintf(L.app_path, sizeof L.app_path, "%s", image);
    tsq_event("spawn", "ts-vehicle-app", "\"pid\":%d", (int)L.app);
    return 0;
}

/* Leave the application of the active slot running (the "car starts"). */
static int reconcile(void)
{
    struct ts_state st;
    char err[200], path[1024];
    if (ts_state_load(L.dev, &st, err, sizeof err) != 0 ||
        ts_slot_file(path, sizeof path, L.dev, st.active, st.image.name) != 0) {
        tsq_event("reconcile", "ts-launch", "\"error\":\"state unreadable\"");
        return -1;
    }
    tsq_event("reconcile", "ts-launch", "\"active\":\"%c\",\"version\":%lld,\"pending\":\"%c\"", st.active,
              (long long)st.image.version, st.pending ? st.pending : '-');
    if (L.app > 0 && strcmp(L.app_path, path) == 0) {
        return 0;
    }
    return start_app(path);
}

static void trial_done(void)
{
    struct tsq_trial_reply r;
    memset(&r, 0, sizeof r);
    r.healthy = L.trial.state == TS_TRIAL_HEALTHY;
    r.beats = (int32_t)L.trial.beats;
    r.ticks = (int32_t)L.trial.ticks;
    snprintf(r.why, sizeof r.why, "%s", L.trial.why);
    tsq_event("trial", "ts-launch", "\"verdict\":\"%s\",\"beats\":%d,\"ticks\":%d",
              ts_trial_state_name(L.trial.state), (int)r.beats, (int)r.ticks);
    if (!r.healthy) {
        stop(&L.app, "ts-vehicle-app");
    }
    MsgReply(L.trial_rcvid, EOK, &r, sizeof r);
    L.trial_on = 0;
}

static void trial_start(int rcvid, struct tsq_trial_msg *m)
{
    m->path[sizeof m->path - 1] = '\0';
    L.trial_rcvid = rcvid;
    L.trial_on = 1;
    ts_trial_start(&L.trial, &L.p);
    tsq_event("trial-boot", "ts-launch", "\"beats_needed\":%lld,\"max_ticks\":%lld",
              (long long)L.p.beats_needed, (long long)L.p.max_ticks);
    if (start_app(m->path) != 0) {
        ts_trial_fault(&L.trial, "trial image did not start");
        trial_done();
    }
}

static void reap(void)
{
    int status;
    pid_t pid;
    while ((pid = waitpid(-1, &status, WNOHANG)) > 0) {
        int sig = WIFSIGNALED(status) ? WTERMSIG(status) : 0;
        if (pid == L.agent) {
            L.agent_done = 1;
            L.agent_exit = sig ? 6 : WEXITSTATUS(status);
            L.agent = -1;
            tsq_event("exit", "ts-agent", "\"code\":%d,\"signal\":%d", L.agent_exit, sig);
        } else if (pid == L.app) {
            L.app = -1;
            tsq_event("exit", "ts-vehicle-app", "\"signal\":%d", sig);
            if (L.trial_on && ts_trial_fault(&L.trial, "application process ended") != TS_TRIAL_RUNNING) {
                trial_done();
            }
        } else if (pid == L.slotd) {
            L.slotd = -1;
            tsq_event("exit", "ts-slotd", "\"signal\":%d", sig);
        }
    }
}

static void on_pulse(const struct _pulse *p)
{
    pid_t from = (pid_t)p->value.sival_int;
    enum ts_trial_state s = TS_TRIAL_RUNNING;
    switch (p->code) {
    case _PULSE_CODE_DISCONNECT:
        ConnectDetach(p->scoid);
        return;
    case TSQ_PULSE_TICK:
        reap();
        if (L.trial_on) {
            s = ts_trial_tick(&L.trial);
        }
        break;
    case TSQ_PULSE_BEAT:
        if (L.trial_on && from == L.app) {
            s = ts_trial_beat(&L.trial);
        }
        break;
    case TSQ_PULSE_FAULT:
        if (L.trial_on && from == L.app) {
            s = ts_trial_fault(&L.trial, "application reported a fault");
        }
        break;
    default:
        return;
    }
    if (L.trial_on && s != TS_TRIAL_RUNNING) {
        trial_done();
    }
}

static int serve(void)
{
    union {
        struct _pulse pulse;
        uint16_t type;
        struct tsq_trial_msg trial;
    } msg;
    struct _msg_info info;
    while (!L.agent_done) {
        int rcvid = MsgReceive(L.att->chid, &msg, sizeof msg, &info);
        if (rcvid == -1) {
            if (errno == EINTR) {
                continue;
            }
            fprintf(stderr, "ts-launch: MsgReceive: %s\n", strerror(errno));
            return -1;
        }
        if (rcvid == 0) {
            on_pulse(&msg.pulse);
        } else if (msg.type == _IO_CONNECT) {
            MsgReply(rcvid, EOK, NULL, 0); /* name_open */
        } else if (msg.type == TSQ_MSG_TRIAL && info.pid == L.agent && !L.trial_on) {
            trial_start(rcvid, &msg.trial);
        } else {
            MsgError(rcvid, msg.type == TSQ_MSG_TRIAL ? EPERM : ENOSYS);
        }
    }
    L.trial_on = 0; /* ts-agent gone mid-trial: nobody waits for the verdict */
    return 0;
}

static int start_daemons(void)
{
    char exe[1024], agent[1024];
    char *slotd_argv[] = {exe, "--dev", (char *)L.dev, NULL};
    if (ts_path(exe, sizeof exe, "%s/ts-slotd", L.bin) != 0 || (L.slotd = tsq_spawn(exe, slotd_argv)) < 0) {
        return -1;
    }
    tsq_event("spawn", "ts-slotd", "\"pid\":%d", (int)L.slotd);
    int64_t t = 0;
    while (access(TSQ_DEV_STATUS, F_OK) != 0 && t++ < L.p.max_ticks) {
        nap_tick();
    }
    int fd = open(TSQ_DEV_STATUS, O_RDONLY);
    if (fd < 0 || reconcile() != 0) {
        fprintf(stderr, "ts-launch: ts-slotd or the device folder is not ready\n");
        return -1;
    }
    char *agent_argv[14] = {agent, "--dev", (char *)L.dev, "--client", (char *)ts_conf_get(&L.opt, "client"),
                            "--boot", (char *)ts_conf_get(&L.opt, "boot"), "--scenario",
                            (char *)ts_conf_get(&L.opt, "scenario")};
    int n = 9;
    if (ts_conf_get(&L.opt, "resume") != NULL) {
        agent_argv[n++] = "--resume";
    }
    if (ts_conf_get(&L.opt, "hold-at") != NULL) { /* crash-cut run: ts-agent stops at this point */
        agent_argv[n++] = "--hold-at";
        agent_argv[n++] = (char *)ts_conf_get(&L.opt, "hold-at");
    }
    if (ts_path(agent, sizeof agent, "%s/ts-agent", L.bin) != 0 || (L.agent = tsq_spawn(agent, agent_argv)) < 0) {
        close(fd);
        return -1;
    }
    tsq_event("spawn", "ts-agent", "\"pid\":%d", (int)L.agent);
    int32_t writer = (int32_t)L.agent;
    int st = devctl(fd, DCMD_TSQ_SET_WRITER, &writer, sizeof writer, NULL);
    close(fd);
    if (st != EOK) {
        fprintf(stderr, "ts-launch: devctl SET_WRITER: %s\n", strerror(st));
        return -1;
    }
    return 0;
}

static int start_timer(timer_t *timer)
{
    struct sigevent ev;
    struct itimerspec its;
    int coid = ConnectAttach(0, 0, L.att->chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) {
        return -1;
    }
    SIGEV_PULSE_INIT(&ev, coid, SIGEV_PULSE_PRIO_INHERIT, TSQ_PULSE_TICK, 0);
    memset(&its, 0, sizeof its);
    its.it_value.tv_sec = its.it_interval.tv_sec = (time_t)(L.p.tick_msec / 1000);
    its.it_value.tv_nsec = its.it_interval.tv_nsec = (long)(L.p.tick_msec % 1000) * 1000000L;
    return timer_create(CLOCK_MONOTONIC, &ev, timer) == 0 && timer_settime(*timer, 0, &its, NULL) == 0 ? 0 : -1;
}

int main(int argc, char **argv)
{
    char err[256];
    timer_t timer;
    L.slotd = L.agent = L.app = -1;
    for (int i = 1; i < argc; i++) {
        int ok = strcmp(argv[i], "--resume") == 0 ? ts_conf_set(&L.opt, "resume", "1") == 0
                 : strncmp(argv[i], "--", 2) == 0 && i + 1 < argc && ts_conf_set(&L.opt, argv[i] + 2, argv[i + 1]) == 0;
        if (!ok) {
            fprintf(stderr, "usage: ts-launch --bin DIR --dev DIR --client FILE --boot FILE --scenario DIR [--resume] [--hold-at K]\n");
            return 2;
        }
        i += strcmp(argv[i], "--resume") != 0;
    }
    L.bin = ts_conf_get(&L.opt, "bin");
    L.dev = ts_conf_get(&L.opt, "dev");
    const char *boot = ts_conf_get(&L.opt, "boot");
    if (L.bin == NULL || L.dev == NULL || boot == NULL || ts_conf_load(&L.boot, boot, err, sizeof err) != 0 ||
        ts_trial_policy_load(&L.boot, &L.p) != 0) {
        fprintf(stderr, "ts-launch: need --bin, --dev and a boot config with a trial policy\n");
        return 2;
    }
    if (tsq_lock_and_drop("ts-launch") != 0) {
        return 2;
    }
    if ((L.att = name_attach(NULL, TSQ_LAUNCH_NAME, 0)) == NULL) {
        fprintf(stderr, "ts-launch: name_attach %s: %s\n", TSQ_LAUNCH_NAME, strerror(errno));
        return 2;
    }
    int rc = 2;
    if (start_timer(&timer) == 0 && start_daemons() == 0 && serve() == 0) {
        reconcile();
        rc = L.agent_exit;
    }
    tsq_event("done", "ts-launch", "\"agent_exit\":%d", rc);
    stop(&L.agent, "ts-agent");
    stop(&L.app, "ts-vehicle-app");
    stop(&L.slotd, "ts-slotd");
    name_detach(L.att, 0);
    return rc;
}

#else
#include <stdio.h>
int main(void)
{
    fprintf(stderr, "ts-launch runs on QNX 8.0 only (make qnx on the target)\n");
    return 2;
}
#endif /* __QNX__ */
