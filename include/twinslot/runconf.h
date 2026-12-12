/* SPDX-License-Identifier: Apache-2.0 */
/*
 * The inputs of one install run, loaded the same way by the host harness
 * (src/host/ts-run.c) and the QNX installer (src/qnx/ts-agent.c):
 *   client.conf   limits (verify.h)
 *   boot.conf     trial boot policy (install.h, trial.h)
 *   <scenario>/scenario.conf   injected clock "now" and the ECU name
 *   <scenario>/repo/           the update repository
 */
#ifndef TWINSLOT_RUNCONF_H
#define TWINSLOT_RUNCONF_H

#include <stddef.h>

#include "twinslot/install.h"
#include "twinslot/trial.h"
#include "twinslot/util.h"

struct ts_runconf {
    struct ts_conf client, boot, scenario;
    struct ts_trial_policy trial; /* filled only when want_trial was set */
    char repo[1024];
};

/* Load the three files and fill a->limits, a->trial_boots, a->now, a->ecu
 * and a->repo_dir (pointing into rc, which must outlive a). With want_trial
 * the trial policy must be present too. Returns 0, or -1 with err. */
int ts_runconf_load(struct ts_runconf *rc, struct ts_install_args *a, const char *client,
                    const char *boot, const char *scenario, int want_trial, char *err,
                    size_t err_cap);

/* Exit code for an outcome, shared by ts-run and ts-agent:
 * 0 committed, 1 rejected, 2 error, 3 no update, 4 rolled back, 5 idle. */
int ts_outcome_exit(enum ts_outcome o);

#endif
