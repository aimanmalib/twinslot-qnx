/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Uptane-style metadata files (twinslot subset, docs/decisions/0003).
 *
 * File shape: {"signed":{...},"signatures":[{"signer":"<key id>","sig":"<hex>"}]}
 * Signatures cover the exact bytes of the "signed" object as stored in the
 * file, so there is no re-serialisation step to disagree about.
 * Key id = lower-case hex SHA-256 of the 32-byte Ed25519 public key.
 * "expires" is whole Unix seconds; the caller injects "now".
 *
 * The parser is strict: unknown fields, repeated fields, escapes in strings,
 * signs or leading zeros in numbers are all rejected as malformed.
 */
#ifndef TWINSLOT_META_H
#define TWINSLOT_META_H

#include <stddef.h>
#include <stdint.h>

#include "twinslot/crypto.h"

#define TS_MAX_KEYS 8
#define TS_MAX_SIGS 8
#define TS_MAX_TARGETS 8
#define TS_ID_HEX 65 /* 64 hex digits + NUL */
#define TS_NAME_MAX 64

enum ts_role { TS_ROLE_ROOT, TS_ROLE_TIMESTAMP, TS_ROLE_SNAPSHOT, TS_ROLE_TARGETS, TS_ROLE_COUNT };

struct ts_key {
    char id[TS_ID_HEX];
    uint8_t pub[TS_ED25519_PUBLIC_LEN];
};

struct ts_role_keys {
    int count;
    int64_t quorum; /* signatures needed from distinct listed keys */
    char ids[TS_MAX_KEYS][TS_ID_HEX];
};

/* A metadata file named by another one (timestamp -> snapshot -> targets). */
struct ts_file_ref {
    int64_t version;
    int64_t length;
    uint8_t sha256[TS_SHA256_LEN];
};

struct ts_target {
    char name[TS_NAME_MAX]; /* [A-Za-z0-9._-], not "." or ".." */
    char ecu[TS_NAME_MAX];  /* Director only: which ECU installs it; "" in the Image repo */
    int64_t version;
    int64_t length;
    uint8_t sha256[TS_SHA256_LEN];
};

struct ts_sig {
    char signer[TS_ID_HEX];
    uint8_t sig[TS_ED25519_SIG_LEN];
};

struct ts_meta {
    enum ts_role role;
    int64_t version;
    int64_t expires;
    /* root */
    int nkeys;
    struct ts_key keys[TS_MAX_KEYS];
    struct ts_role_keys roles[TS_ROLE_COUNT];
    /* timestamp: snapshot it vouches for; snapshot: targets it vouches for */
    struct ts_file_ref ref;
    /* targets */
    int ntargets;
    struct ts_target targets[TS_MAX_TARGETS];
    /* envelope */
    int nsigs;
    struct ts_sig sigs[TS_MAX_SIGS];
    size_t signed_off, signed_len; /* the signed bytes within the file */
};

/* Parse buf[0..len). Returns 0, or -1 when the file is malformed. */
int ts_meta_parse(const char *buf, size_t len, struct ts_meta *out);

const char *ts_role_name(enum ts_role role);

/* Count distinct keys listed for role in root whose signature over the signed
 * bytes of m verifies, and compare with the role's quorum. 1 = met. */
int ts_meta_quorum_met(const struct ts_meta *root, enum ts_role role,
                       const struct ts_meta *m, const char *file);

#endif
