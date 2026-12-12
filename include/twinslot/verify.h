/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Uptane-style update check (twinslot subset; see docs/decisions/0003).
 *
 * Two repositories are checked the same way, Director then Image:
 *   root (with rotation <v>.root.json) -> timestamp -> snapshot -> targets.
 * Each step checks the role's signature quorum from the trusted root, the
 * version against the trusted copy (never backwards), and expiry against the
 * caller's clock. Then the Director's target for this ECU must match the Image
 * repository's target exactly, be newer than the installed version, and the
 * image file must have exactly the declared length and SHA-256.
 *
 * Layout: <trusted>/{director,image}/{root,timestamp,snapshot,targets}.json
 *         <repo>/{director,image}/{root,timestamp,snapshot,targets}.json,
 *         <repo>/{director,image}/<v>.root.json, <repo>/image/targets/<name>
 * Only root.json is required in <trusted> (first update).
 */
#ifndef TWINSLOT_VERIFY_H
#define TWINSLOT_VERIFY_H

#include <stdint.h>

#include "twinslot/meta.h"

enum ts_verdict { TS_ACCEPTED, TS_NO_UPDATE, TS_REJECTED };

/* Why an update was rejected. Names (ts_reason_name) appear in logs and in
 * scenarios/attacks/<name>/scenario.conf. */
enum ts_reason {
    TS_R_NONE,
    TS_R_MISSING,         /* missing-file */
    TS_R_MALFORMED,       /* malformed */
    TS_R_TOO_LARGE,       /* metadata-too-large */
    TS_R_WRONG_TYPE,      /* wrong-type */
    TS_R_SIGNATURES,      /* signature-quorum */
    TS_R_ROLLBACK,        /* rollback */
    TS_R_EXPIRED,         /* expired */
    TS_R_SNAPSHOT,        /* snapshot-mismatch */
    TS_R_DIRECTOR_IMAGE,  /* director-image-mismatch */
    TS_R_LENGTH_EXCEEDED, /* length-exceeded */
    TS_R_LENGTH_SHORT,    /* length-short */
    TS_R_HASH,            /* target-hash-mismatch */
    TS_R_INTERNAL         /* internal-error */
};

/* Limits come from config/client.conf (ts_limits_load). */
struct ts_limits {
    int64_t max_meta_bytes;
    int64_t max_target_bytes;
    int64_t max_root_rotations;
};

struct ts_verify_args {
    const char *trusted_dir;
    const char *repo_dir;
    const char *ecu;
    int64_t now;               /* Unix seconds, injected by the caller */
    int64_t installed_version; /* version running in the active slot */
    struct ts_limits limits;
    int commit;                /* on ACCEPTED, store the new metadata as trusted */
};

struct ts_verify_result {
    enum ts_verdict verdict;
    enum ts_reason reason;
    char detail[160];         /* which repository / role / file */
    struct ts_target update;  /* valid when ACCEPTED */
};

/* Run the whole check. Returns the verdict (also in r->verdict). */
enum ts_verdict ts_verify_update(const struct ts_verify_args *a, struct ts_verify_result *r);

const char *ts_reason_name(enum ts_reason reason);

struct ts_conf;
/* Fill limits from a loaded client config. Returns 0 or -1. */
int ts_limits_load(const struct ts_conf *c, struct ts_limits *lim);

#endif
