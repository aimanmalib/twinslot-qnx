/* SPDX-License-Identifier: Apache-2.0 */
/* Strict parser for twinslot metadata files; see include/twinslot/meta.h. */
#include "twinslot/meta.h"

#include <stdlib.h>
#include <string.h>

#include "twinslot/util.h"

#define JSMN_STRICT
#define JSMN_STATIC
#include "jsmn.h"

#define MAX_TOKENS 1024
#define MAX_FIELDS 6

static const char *const role_names[TS_ROLE_COUNT] = {"root", "timestamp", "snapshot", "targets"};

const char *ts_role_name(enum ts_role role)
{
    return (unsigned)role < TS_ROLE_COUNT ? role_names[role] : "?";
}

struct cur {
    const char *js;
    const jsmntok_t *t;
    int n;
};

/* Index just past the token at i and everything nested in it. */
static int skip(const struct cur *c, int i)
{
    int pending = 1;
    while (pending > 0 && i < c->n) {
        pending += c->t[i].size - 1;
        i++;
    }
    return i;
}

static int tok_len(const struct cur *c, int i)
{
    return c->t[i].end - c->t[i].start;
}

static int str_is(const struct cur *c, int i, const char *lit)
{
    return c->t[i].type == JSMN_STRING && (size_t)tok_len(c, i) == strlen(lit) &&
           memcmp(c->js + c->t[i].start, lit, strlen(lit)) == 0;
}

static int get_str(const struct cur *c, int i, char *out, size_t cap)
{
    int n = tok_len(c, i);
    if (c->t[i].type != JSMN_STRING || n <= 0 || (size_t)n >= cap ||
        memchr(c->js + c->t[i].start, '\\', (size_t)n) != NULL) {
        return -1;
    }
    memcpy(out, c->js + c->t[i].start, (size_t)n);
    out[n] = '\0';
    return 0;
}

static int get_int(const struct cur *c, int i, int64_t *out)
{
    if (c->t[i].type != JSMN_PRIMITIVE) {
        return -1;
    }
    return ts_parse_int(c->js + c->t[i].start, (size_t)tok_len(c, i), out);
}

static int get_hex(const struct cur *c, int i, uint8_t *out, size_t n)
{
    if (c->t[i].type != JSMN_STRING) {
        return -1;
    }
    return ts_hex_decode(out, n, c->js + c->t[i].start, (size_t)tok_len(c, i));
}

static int get_id(const struct cur *c, int i, char out[TS_ID_HEX])
{
    uint8_t raw[TS_SHA256_LEN];
    return (get_hex(c, i, raw, sizeof raw) == 0 && get_str(c, i, out, TS_ID_HEX) == 0) ? 0 : -1;
}

/* Map the fields of the object at obj onto names[]: vals[k] = value token or
 * -1. Unknown, repeated or non-string keys fail. Returns 0 or -1. */
static int fields(const struct cur *c, int obj, const char *const *names, int count, int *vals)
{
    if (obj >= c->n || c->t[obj].type != JSMN_OBJECT) {
        return -1;
    }
    for (int k = 0; k < count; k++) {
        vals[k] = -1;
    }
    int j = obj + 1;
    for (int f = 0; f < c->t[obj].size; f++) {
        int k = 0;
        while (k < count && !str_is(c, j, names[k])) {
            k++;
        }
        if (k == count || vals[k] >= 0) {
            return -1;
        }
        vals[k] = j + 1;
        j = skip(c, j + 1);
    }
    return 0;
}

/* Like fields(), and every name listed before `optional_from` must be present. */
static int need(const struct cur *c, int obj, const char *const *names, int count,
                int optional_from, int *vals)
{
    if (fields(c, obj, names, count, vals) != 0) {
        return -1;
    }
    for (int k = 0; k < optional_from; k++) {
        if (vals[k] < 0) {
            return -1;
        }
    }
    return 0;
}

static int valid_name(const char *s)
{
    if (strcmp(s, ".") == 0 || strcmp(s, "..") == 0) {
        return 0;
    }
    return strspn(s, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-") ==
           strlen(s);
}

static int parse_ref(const struct cur *c, int obj, struct ts_file_ref *ref)
{
    static const char *const names[] = {"version", "length", "sha256"};
    int v[3];
    if (need(c, obj, names, 3, 3, v) != 0 || get_int(c, v[0], &ref->version) != 0 ||
        get_int(c, v[1], &ref->length) != 0 ||
        get_hex(c, v[2], ref->sha256, sizeof ref->sha256) != 0) {
        return -1;
    }
    return 0;
}

static int parse_keys(const struct cur *c, int obj, struct ts_meta *m)
{
    static const char *const names[] = {"ed25519"};
    if (obj >= c->n || c->t[obj].type != JSMN_OBJECT || c->t[obj].size > TS_MAX_KEYS) {
        return -1;
    }
    int j = obj + 1;
    for (int k = 0; k < c->t[obj].size; k++) {
        struct ts_key *key = &m->keys[m->nkeys];
        uint8_t digest[TS_SHA256_LEN];
        char hex[TS_ID_HEX];
        int v[1];
        if (get_id(c, j, key->id) != 0 || need(c, j + 1, names, 1, 1, v) != 0 ||
            get_hex(c, v[0], key->pub, sizeof key->pub) != 0 ||
            ts_sha256(digest, key->pub, sizeof key->pub) != TS_CRYPTO_OK) {
            return -1;
        }
        ts_hex_encode(hex, digest, sizeof digest);
        if (strcmp(hex, key->id) != 0) {
            return -1; /* a key id must name exactly one public key */
        }
        for (int p = 0; p < m->nkeys; p++) {
            if (strcmp(m->keys[p].id, key->id) == 0) {
                return -1;
            }
        }
        m->nkeys++;
        j = skip(c, j + 1);
    }
    return 0;
}

static int known_key(const struct ts_meta *m, const char *id)
{
    for (int k = 0; k < m->nkeys; k++) {
        if (strcmp(m->keys[k].id, id) == 0) {
            return 1;
        }
    }
    return 0;
}

static int parse_role_keys(const struct cur *c, int obj, struct ts_role_keys *r)
{
    static const char *const names[] = {"keyids", "quorum"};
    int v[2];
    if (need(c, obj, names, 2, 2, v) != 0 || get_int(c, v[1], &r->quorum) != 0 ||
        c->t[v[0]].type != JSMN_ARRAY || c->t[v[0]].size > TS_MAX_KEYS) {
        return -1;
    }
    for (int k = 0; k < c->t[v[0]].size; k++) {
        if (get_id(c, v[0] + 1 + k, r->ids[k]) != 0) {
            return -1;
        }
        for (int p = 0; p < k; p++) {
            if (strcmp(r->ids[p], r->ids[k]) == 0) {
                return -1;
            }
        }
    }
    r->count = c->t[v[0]].size;
    return (r->quorum >= 1 && r->quorum <= r->count) ? 0 : -1;
}

static int parse_root(const struct cur *c, int keys, int roles, struct ts_meta *m)
{
    int v[TS_ROLE_COUNT];
    if (parse_keys(c, keys, m) != 0 || need(c, roles, role_names, TS_ROLE_COUNT, TS_ROLE_COUNT, v) != 0) {
        return -1;
    }
    for (int r = 0; r < TS_ROLE_COUNT; r++) {
        if (parse_role_keys(c, v[r], &m->roles[r]) != 0) {
            return -1;
        }
        for (int k = 0; k < m->roles[r].count; k++) {
            if (!known_key(m, m->roles[r].ids[k])) {
                return -1;
            }
        }
    }
    return 0;
}

static int parse_targets(const struct cur *c, int obj, struct ts_meta *m)
{
    static const char *const names[] = {"version", "length", "sha256", "ecu"};
    if (obj >= c->n || c->t[obj].type != JSMN_OBJECT || c->t[obj].size > TS_MAX_TARGETS) {
        return -1;
    }
    int j = obj + 1;
    for (int k = 0; k < c->t[obj].size; k++) {
        struct ts_target *t = &m->targets[k];
        int v[4];
        if (get_str(c, j, t->name, sizeof t->name) != 0 || !valid_name(t->name) ||
            need(c, j + 1, names, 4, 3, v) != 0 || get_int(c, v[0], &t->version) != 0 ||
            get_int(c, v[1], &t->length) != 0 || get_hex(c, v[2], t->sha256, sizeof t->sha256) != 0 ||
            (v[3] >= 0 && get_str(c, v[3], t->ecu, sizeof t->ecu) != 0)) {
            return -1;
        }
        for (int p = 0; p < k; p++) {
            if (strcmp(m->targets[p].name, t->name) == 0) {
                return -1;
            }
        }
        j = skip(c, j + 1);
    }
    m->ntargets = c->t[obj].size;
    return 0;
}

static int parse_signed(const struct cur *c, int obj, struct ts_meta *m)
{
    /* The fourth field is "keys" for root, "snapshot" for timestamp, "targets" otherwise. */
    static const char *const names[TS_ROLE_COUNT][5] = {
        {"_type", "version", "expires", "keys", "roles"},
        {"_type", "version", "expires", "snapshot", NULL},
        {"_type", "version", "expires", "targets", NULL},
        {"_type", "version", "expires", "targets", NULL},
    };
    int v[5];
    for (int r = 0; r < TS_ROLE_COUNT; r++) {
        int count = r == TS_ROLE_ROOT ? 5 : 4;
        if (need(c, obj, names[r], count, count, v) == 0 && str_is(c, v[0], role_names[r])) {
            m->role = (enum ts_role)r;
            break;
        }
        if (r == TS_ROLE_COUNT - 1) {
            return -1;
        }
    }
    if (get_int(c, v[1], &m->version) != 0 || m->version < 1 || get_int(c, v[2], &m->expires) != 0) {
        return -1;
    }
    switch (m->role) {
    case TS_ROLE_ROOT:
        return parse_root(c, v[3], v[4], m);
    case TS_ROLE_TARGETS:
        return parse_targets(c, v[3], m);
    default:
        return parse_ref(c, v[3], &m->ref);
    }
}

static int parse_sigs(const struct cur *c, int arr, struct ts_meta *m)
{
    static const char *const names[] = {"signer", "sig"};
    if (c->t[arr].type != JSMN_ARRAY || c->t[arr].size > TS_MAX_SIGS) {
        return -1;
    }
    int j = arr + 1;
    for (int k = 0; k < c->t[arr].size; k++) {
        int v[2];
        if (need(c, j, names, 2, 2, v) != 0 || get_id(c, v[0], m->sigs[k].signer) != 0 ||
            get_hex(c, v[1], m->sigs[k].sig, sizeof m->sigs[k].sig) != 0) {
            return -1;
        }
        j = skip(c, j);
    }
    m->nsigs = c->t[arr].size;
    return 0;
}

int ts_meta_parse(const char *buf, size_t len, struct ts_meta *out)
{
    static const char *const names[] = {"signed", "signatures"};
    memset(out, 0, sizeof *out);
    jsmntok_t *tokens = malloc(sizeof *tokens * MAX_TOKENS);
    if (tokens == NULL) {
        return -1;
    }
    jsmn_parser p;
    jsmn_init(&p);
    int n = jsmn_parse(&p, buf, len, tokens, MAX_TOKENS);
    struct cur c = {buf, tokens, n};
    int v[2];
    int rc = -1;
    /* One top-level object that spans the whole file (trailing newline allowed). */
    if (n > 0 && tokens[0].start == 0 && skip(&c, 0) == n &&
        strspn(buf + tokens[0].end, "\n") == len - (size_t)tokens[0].end &&
        need(&c, 0, names, 2, 2, v) == 0 && parse_signed(&c, v[0], out) == 0 &&
        parse_sigs(&c, v[1], out) == 0) {
        out->signed_off = (size_t)tokens[v[0]].start;
        out->signed_len = (size_t)(tokens[v[0]].end - tokens[v[0]].start);
        rc = 0;
    }
    free(tokens);
    return rc;
}

int ts_meta_quorum_met(const struct ts_meta *root, enum ts_role role,
                       const struct ts_meta *m, const char *file)
{
    const struct ts_role_keys *r = &root->roles[role];
    const uint8_t *msg = (const uint8_t *)file + m->signed_off;
    int64_t good = 0;
    for (int k = 0; k < r->count; k++) {
        const struct ts_key *key = NULL;
        for (int p = 0; p < root->nkeys; p++) {
            if (strcmp(root->keys[p].id, r->ids[k]) == 0) {
                key = &root->keys[p];
            }
        }
        for (int s = 0; key != NULL && s < m->nsigs; s++) {
            if (strcmp(m->sigs[s].signer, key->id) == 0 &&
                ts_ed25519_verify(m->sigs[s].sig, key->pub, msg, m->signed_len)) {
                good++; /* one count per key, however many signatures name it */
                break;
            }
        }
    }
    return r->quorum >= 1 && good >= r->quorum;
}
