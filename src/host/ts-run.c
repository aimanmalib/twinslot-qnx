/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-run: the host harness for the A/B installer in src/core/install.c.
 * One process plays the whole device; the trial boot is simulated.
 *
 *   ts-run --dev DIR --init --image FILE --name NAME --version N
 *   ts-run --dev DIR --client FILE --boot FILE --scenario DIR [--resume]
 *          [--trial ok|fail] [--kill-at K] [--points] [--jsonl]
 *   ts-run --dev DIR --check
 *
 * --kill-at K sends SIGKILL to this process at crash point K (crash.h), the
 * way `kill -9` or a power cut would stop it. --points prints every crash
 * point it passes. Exit: 0 committed, 1 rejected, 2 usage or error,
 * 3 no update, 4 rolled back, 5 nothing to resume; --check 0 ok, 1 broken.
 */
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "twinslot/crash.h"
#include "twinslot/install.h"
#include "twinslot/util.h"

struct run {
    long kill_at;
    int points, jsonl, healthy;
};

static int usage(const char *msg)
{
    fprintf(stderr, "ts-run: %s\n"
                    "usage: ts-run --dev DIR --init --image FILE --name NAME --version N\n"
                    "       ts-run --dev DIR --client FILE --boot FILE --scenario DIR [--resume]\n"
                    "              [--trial ok|fail] [--kill-at K] [--points] [--jsonl]\n"
                    "       ts-run --dev DIR --check\n", msg);
    return 2;
}

static void on_point(int k, const char *step, const char *what, void *ctx)
{
    struct run *run = ctx;
    if (run->points) {
        printf(run->jsonl ? "{\"event\":\"point\",\"k\":%d,\"step\":\"%s\",\"what\":\"%s\"}\n"
                          : "point %d %s: %s\n", k, step, what);
    }
    if (k == run->kill_at) {
        printf(run->jsonl ? "{\"event\":\"kill\",\"k\":%d,\"step\":\"%s\",\"what\":\"%s\"}\n"
                          : "KILL at point %d %s: %s\n", k, step, what);
        fflush(stdout);
        raise(SIGKILL);
    }
}

static void on_log(void *ctx, const char *step, const char *detail)
{
    const struct run *run = ctx;
    if (run->jsonl) {
        printf("{\"event\":\"step\",\"step\":\"%s\",\"detail\":\"", step);
        ts_json_puts(detail);
        printf("\"}\n");
    } else {
        printf("%-8s %s\n", step, detail);
    }
}

static int on_trial(void *ctx, const char *path, const struct ts_image *img)
{
    (void)path;
    (void)img;
    return ((const struct run *)ctx)->healthy;
}

static int check(const char *dev)
{
    char err[256];
    struct ts_state st;
    if (ts_device_check(dev, err, sizeof err) != 0) {
        printf("BROKEN %s\n", err);
        return 1;
    }
    ts_state_load(dev, &st, err, sizeof err);
    printf("OK slot %c runs %s version %lld (failed_version %lld)\n", st.active, st.image.name,
           (long long)st.image.version, (long long)st.failed_version);
    return 0;
}

static int load(struct ts_conf *c, const char *path)
{
    char err[256];
    if (path == NULL || ts_conf_load(c, path, err, sizeof err) != 0) {
        fprintf(stderr, "ts-run: %s\n", path == NULL ? "config path missing" : err);
        return -1;
    }
    return 0;
}

int main(int argc, char **argv)
{
    struct run run = {.kill_at = -1, .healthy = 1};
    struct ts_conf opt, client, boot, sc;
    int init = 0, resume = 0, do_check = 0;
    memset(&opt, 0, sizeof opt);
    for (int i = 1; i < argc; i++) {
        const char *o = argv[i];
        if (strcmp(o, "--init") == 0) {
            init = 1;
        } else if (strcmp(o, "--resume") == 0) {
            resume = 1;
        } else if (strcmp(o, "--check") == 0) {
            do_check = 1;
        } else if (strcmp(o, "--points") == 0) {
            run.points = 1;
        } else if (strcmp(o, "--jsonl") == 0) {
            run.jsonl = 1;
        } else if (strncmp(o, "--", 2) == 0 && i + 1 < argc) {
            if (ts_conf_set(&opt, o + 2, argv[++i]) != 0) {
                return usage("value too long");
            }
        } else {
            return usage("unknown option or missing value");
        }
    }
    const char *dev = ts_conf_get(&opt, "dev");
    if (dev == NULL) {
        return usage("--dev is required");
    }
    if (do_check) {
        return check(dev);
    }
    if (init) {
        int64_t version;
        char err[256];
        const char *image = ts_conf_get(&opt, "image"), *name = ts_conf_get(&opt, "name");
        if (image == NULL || name == NULL ||
            ts_conf_int(&opt, "version", 0, INT64_C(999999999999999), &version) != 0) {
            return usage("--init needs --image, --name and --version");
        }
        if (ts_device_init(dev, image, name, version, err, sizeof err) != 0) {
            fprintf(stderr, "ts-run: %s\n", err);
            return 2;
        }
        return check(dev);
    }
    const char *trial = ts_conf_get(&opt, "trial"), *scenario = ts_conf_get(&opt, "scenario");
    if (trial != NULL && strcmp(trial, "ok") != 0 && strcmp(trial, "fail") != 0) {
        return usage("--trial is ok or fail");
    }
    run.healthy = trial == NULL || strcmp(trial, "ok") == 0;
    int64_t kill_at = -1;
    if (ts_conf_get(&opt, "kill-at") != NULL && ts_conf_int(&opt, "kill-at", 1, 1000000, &kill_at) != 0) {
        return usage("--kill-at is a point number from 1");
    }
    run.kill_at = (long)kill_at;

    struct ts_install_args a;
    char path[1024], repo[1024];
    memset(&a, 0, sizeof a);
    if (scenario == NULL || load(&client, ts_conf_get(&opt, "client")) != 0 ||
        load(&boot, ts_conf_get(&opt, "boot")) != 0 ||
        ts_path(path, sizeof path, "%s/scenario.conf", scenario) != 0 || load(&sc, path) != 0 ||
        ts_path(repo, sizeof repo, "%s/repo", scenario) != 0) {
        return usage("need --client, --boot and --scenario");
    }
    if (ts_limits_load(&client, &a.limits) != 0 || ts_boot_load(&boot, &a.trial_boots) != 0 ||
        ts_conf_int(&sc, "now", 0, INT64_C(999999999999999), &a.now) != 0 ||
        (a.ecu = ts_conf_get(&sc, "ecu")) == NULL) {
        return usage("config or scenario lacks a valid value");
    }
    a.dev = dev;
    a.repo_dir = repo;
    a.trial = on_trial;
    a.log = on_log;
    a.ctx = &run;
    ts_crash_set(on_point, &run);

    struct ts_install_result r;
    enum ts_outcome o = resume ? ts_install_resume(&a, &r) : ts_install_update(&a, &r);
    printf(run.jsonl ? "{\"event\":\"result\",\"outcome\":\"%s\",\"points\":%d}\n" : "%s after %d crash points\n",
           ts_outcome_name(o), ts_crash_count());
    static const int codes[] = {0, 4, 3, 1, 5, 2};
    return codes[o];
}
