/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-verify: run the update check from src/core/verify.c on one update.
 *
 *   ts-verify --client config/client.conf --scenario scenarios/attacks/rollback
 *   ts-verify --client FILE --trusted DIR --repo DIR --ecu ID --now SECONDS --installed N
 *   options: --commit  store the accepted metadata as the new trusted state
 *            --jsonl   print one JSON line instead of text
 *
 * A scenario folder holds trusted/, repo/ and scenario.conf (now, ecu,
 * installed, expect). Exit: 0 accepted, 1 rejected, 3 no update, 2 usage.
 */
#include <stdio.h>
#include <string.h>

#include "twinslot/util.h"
#include "twinslot/verify.h"

static int usage(const char *msg)
{
    fprintf(stderr, "ts-verify: %s\n"
                    "usage: ts-verify --client FILE (--scenario DIR | --trusted DIR --repo DIR\n"
                    "       --ecu ID --now SECONDS --installed N) [--commit] [--jsonl]\n", msg);
    return 2;
}

static void json_text(const char *s)
{
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') {
            putchar('\\');
        }
        if ((unsigned char)*s >= 0x20) {
            putchar(*s);
        }
    }
}

static void report(const struct ts_verify_result *r, int jsonl)
{
    static const char *const verdicts[] = {"ACCEPTED", "NO-UPDATE", "REJECTED"};
    char hex[2 * TS_SHA256_LEN + 1];
    ts_hex_encode(hex, r->update.sha256, TS_SHA256_LEN);
    if (jsonl) {
        printf("{\"event\":\"verify\",\"verdict\":\"%s\",\"reason\":\"%s\",\"detail\":\"",
               verdicts[r->verdict], ts_reason_name(r->reason));
        json_text(r->detail);
        if (r->verdict == TS_ACCEPTED) {
            printf("\",\"target\":\"%s\",\"version\":%lld,\"length\":%lld,\"sha256\":\"%s\"}\n",
                   r->update.name, (long long)r->update.version, (long long)r->update.length, hex);
        } else {
            printf("\"}\n");
        }
    } else if (r->verdict == TS_ACCEPTED) {
        printf("ACCEPTED %s version %lld (%lld bytes, sha256 %s)\n", r->update.name,
               (long long)r->update.version, (long long)r->update.length, hex);
    } else if (r->verdict == TS_NO_UPDATE) {
        printf("NO-UPDATE (%s)\n", r->detail);
    } else {
        printf("REJECTED %s (%s)\n", ts_reason_name(r->reason), r->detail);
    }
}

int main(int argc, char **argv)
{
    struct ts_conf client, run;
    struct ts_verify_args a;
    char err[256], trusted[1024], repo[1024], conf_path[1024];
    const char *client_path = NULL, *scenario = NULL;
    int jsonl = 0;
    memset(&a, 0, sizeof a);
    memset(&run, 0, sizeof run);
    for (int i = 1; i < argc; i++) {
        const char *opt = argv[i], *val = i + 1 < argc ? argv[i + 1] : NULL;
        if (strcmp(opt, "--commit") == 0) {
            a.commit = 1;
        } else if (strcmp(opt, "--jsonl") == 0) {
            jsonl = 1;
        } else if (val == NULL) {
            return usage("missing value");
        } else if (strcmp(opt, "--client") == 0) {
            client_path = argv[++i];
        } else if (strcmp(opt, "--scenario") == 0) {
            scenario = argv[++i];
        } else if (strcmp(opt, "--trusted") == 0 || strcmp(opt, "--repo") == 0 ||
                   strcmp(opt, "--ecu") == 0 || strcmp(opt, "--now") == 0 ||
                   strcmp(opt, "--installed") == 0) {
            if (ts_conf_set(&run, opt + 2, argv[++i]) != 0) {
                return usage("value too long");
            }
        } else {
            return usage("unknown option");
        }
    }
    if (client_path == NULL || ts_conf_load(&client, client_path, err, sizeof err) != 0) {
        return usage(client_path == NULL ? "--client is required" : err);
    }
    if (ts_limits_load(&client, &a.limits) != 0) {
        return usage("client config lacks valid max_meta_bytes, max_target_bytes, max_root_rotations");
    }
    if (scenario != NULL) {
        struct ts_conf sc;
        if (ts_path(conf_path, sizeof conf_path, "%s/scenario.conf", scenario) != 0 ||
            ts_conf_load(&sc, conf_path, err, sizeof err) != 0) {
            return usage(err);
        }
        if (ts_path(trusted, sizeof trusted, "%s/trusted", scenario) != 0 ||
            ts_path(repo, sizeof repo, "%s/repo", scenario) != 0) {
            return usage("scenario path too long");
        }
        const char *keys[] = {"ecu", "now", "installed"};
        for (int k = 0; k < 3; k++) {
            if (ts_conf_get(&run, keys[k]) == NULL && ts_conf_get(&sc, keys[k]) != NULL) {
                ts_conf_set(&run, keys[k], ts_conf_get(&sc, keys[k]));
            }
        }
        a.trusted_dir = ts_conf_get(&run, "trusted") ? ts_conf_get(&run, "trusted") : trusted;
        a.repo_dir = ts_conf_get(&run, "repo") ? ts_conf_get(&run, "repo") : repo;
    } else {
        a.trusted_dir = ts_conf_get(&run, "trusted");
        a.repo_dir = ts_conf_get(&run, "repo");
    }
    a.ecu = ts_conf_get(&run, "ecu");
    if (a.trusted_dir == NULL || a.repo_dir == NULL || a.ecu == NULL ||
        ts_conf_int(&run, "now", 0, INT64_C(999999999999999), &a.now) != 0 ||
        ts_conf_int(&run, "installed", 0, INT64_C(999999999999999), &a.installed_version) != 0) {
        return usage("need trusted, repo, ecu, now and installed");
    }
    struct ts_verify_result r;
    enum ts_verdict v = ts_verify_update(&a, &r);
    report(&r, jsonl);
    return v == TS_ACCEPTED ? 0 : v == TS_NO_UPDATE ? 3 : 1;
}
