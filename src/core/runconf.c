/* SPDX-License-Identifier: Apache-2.0 */
/* Inputs of one install run; see include/twinslot/runconf.h. */
#include "twinslot/runconf.h"

#include <stdio.h>
#include <string.h>

static int load(struct ts_conf *c, const char *path, const char *what, char *err, size_t cap)
{
    if (path == NULL) {
        snprintf(err, cap, "%s path missing", what);
        return -1;
    }
    return ts_conf_load(c, path, err, cap);
}

int ts_runconf_load(struct ts_runconf *rc, struct ts_install_args *a, const char *client,
                    const char *boot, const char *scenario, int want_trial, char *err,
                    size_t err_cap)
{
    char path[1024];
    if (load(&rc->client, client, "client config", err, err_cap) != 0 ||
        load(&rc->boot, boot, "boot config", err, err_cap) != 0) {
        return -1;
    }
    if (scenario == NULL || ts_path(path, sizeof path, "%s/scenario.conf", scenario) != 0 ||
        ts_path(rc->repo, sizeof rc->repo, "%s/repo", scenario) != 0) {
        snprintf(err, err_cap, "scenario folder missing or path too long");
        return -1;
    }
    if (load(&rc->scenario, path, "scenario", err, err_cap) != 0) {
        return -1;
    }
    if (ts_limits_load(&rc->client, &a->limits) != 0) {
        snprintf(err, err_cap, "client config lacks a valid limit");
        return -1;
    }
    if (ts_boot_load(&rc->boot, &a->trial_boots) != 0 ||
        (want_trial && ts_trial_policy_load(&rc->boot, &rc->trial) != 0)) {
        snprintf(err, err_cap, "boot config lacks a valid trial policy");
        return -1;
    }
    if (ts_conf_int(&rc->scenario, "now", 0, INT64_C(999999999999999), &a->now) != 0 ||
        (a->ecu = ts_conf_get(&rc->scenario, "ecu")) == NULL) {
        snprintf(err, err_cap, "scenario lacks now or ecu");
        return -1;
    }
    a->repo_dir = rc->repo;
    return 0;
}

int ts_outcome_exit(enum ts_outcome o)
{
    static const int codes[] = {0, 4, 3, 1, 5, 2};
    return codes[o];
}
