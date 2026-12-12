/* SPDX-License-Identifier: Apache-2.0 */
/*
 * The A/B installer: a step journal that survives a kill at any point.
 *
 * Steps of one install (docs/decisions/0004):
 *    1 check     the update check from verify.h (nothing stored yet)
 *    2 journal   <dev>/journal names the update and the spare slot
 *    3 clear     empty the spare slot (the running slot is never touched)
 *    4 copy      image -> spare slot <name>.part
 *    5 re-hash   the copy must have the signed length and SHA-256
 *    6 place     rename <name>.part -> <name>
 *    7 trust     store the checked metadata as the new trusted state
 *    8 pending   state: spare slot on trial
 *    9 trial     count one trial boot, then run the trial (caller's hook)
 *   10 switch    state: commit (spare slot active) or roll back
 *   11 close     remove the journal
 * Before step 8 the running slot and state are untouched, so recovery redoes
 * the work from step 3. From step 8 the state file decides. A trial cut by a
 * crash counts as one boot; after trial_boots tries (config/boot.conf) the
 * update is rolled back.
 */
#ifndef TWINSLOT_INSTALL_H
#define TWINSLOT_INSTALL_H

#include <stdint.h>

#include "twinslot/slots.h"
#include "twinslot/verify.h"

enum ts_outcome {
    TS_INST_COMMITTED,   /* the new slot is active */
    TS_INST_ROLLED_BACK, /* trial failed; the old slot is active again */
    TS_INST_NO_UPDATE,   /* nothing newer, or this version already failed */
    TS_INST_REJECTED,    /* the update check or the copy check refused it */
    TS_INST_IDLE,        /* resume: nothing was in progress */
    TS_INST_ERROR        /* device folder unusable (detail says why) */
};

/* Trial boot hook: start the image in path and report 1 healthy, 0 not. */
typedef int (*ts_trial_fn)(void *ctx, const char *path, const struct ts_image *img);
typedef void (*ts_log_fn)(void *ctx, const char *step, const char *detail);

struct ts_install_args {
    const char *dev;        /* device folder (slots.h) */
    const char *repo_dir;   /* update repository (verify.h layout) */
    const char *ecu;
    int64_t now;            /* Unix seconds, injected by the caller */
    struct ts_limits limits;
    int64_t trial_boots;    /* config/boot.conf */
    ts_trial_fn trial;
    ts_log_fn log;          /* optional */
    void *ctx;
};

struct ts_install_result {
    enum ts_outcome outcome;
    struct ts_verify_result check; /* step 1 (install only) */
    struct ts_image image;         /* the update this run handled */
    char detail[200];
};

/* Run steps 1-11 for the update in repo_dir. Returns TS_INST_ERROR "busy"
 * when an install is already in progress: call ts_install_resume first. */
enum ts_outcome ts_install_update(const struct ts_install_args *a, struct ts_install_result *r);

/* After a restart: finish or undo what a crash interrupted. */
enum ts_outcome ts_install_resume(const struct ts_install_args *a, struct ts_install_result *r);

const char *ts_outcome_name(enum ts_outcome o);

struct ts_conf;
/* Read trial_boots from a loaded config/boot.conf. Returns 0 or -1. */
int ts_boot_load(const struct ts_conf *c, int64_t *trial_boots);

#endif
