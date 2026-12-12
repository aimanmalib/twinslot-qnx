/* SPDX-License-Identifier: Apache-2.0 */
/* Uptane-style update check; see include/twinslot/verify.h. */
#include "twinslot/verify.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "twinslot/util.h"

static const char *const reason_names[] = {
    "none", "missing-file", "malformed", "metadata-too-large", "wrong-type",
    "signature-quorum", "rollback", "expired", "snapshot-mismatch",
    "director-image-mismatch", "length-exceeded", "length-short",
    "target-hash-mismatch", "internal-error",
};

const char *ts_reason_name(enum ts_reason reason)
{
    return (unsigned)reason <= TS_R_INTERNAL ? reason_names[reason] : "?";
}

int ts_limits_load(const struct ts_conf *c, struct ts_limits *lim)
{
    return (ts_conf_int(c, "max_meta_bytes", 256, 1 << 20, &lim->max_meta_bytes) == 0 &&
            ts_conf_int(c, "max_target_bytes", 1, INT64_C(1) << 40, &lim->max_target_bytes) == 0 &&
            ts_conf_int(c, "max_root_rotations", 0, 64, &lim->max_root_rotations) == 0)
               ? 0
               : -1;
}

/* One metadata file: raw bytes (signatures cover a range of them) + parse. */
struct loaded {
    int present;
    char *raw;
    size_t len;
    struct ts_meta m;
};

enum { TS_I_TIMESTAMP, TS_I_SNAPSHOT, TS_I_TARGETS, TS_I_COUNT };

struct repo {
    const char *name; /* "director" or "image" */
    struct loaded root, next_root;
    struct loaded fresh[TS_I_COUNT], trusted[TS_I_COUNT];
};

struct ctx {
    const struct ts_verify_args *a;
    struct ts_verify_result *r;
    struct repo repo[2];
};

static const char *const file_names[TS_I_COUNT] = {"timestamp", "snapshot", "targets"};

static int fail(struct ctx *c, enum ts_reason reason, const char *fmt, ...)
    __attribute__((format(printf, 3, 4)));

static int fail(struct ctx *c, enum ts_reason reason, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(c->r->detail, sizeof c->r->detail, fmt, ap);
    va_end(ap);
    c->r->verdict = TS_REJECTED;
    c->r->reason = reason;
    return -1;
}

static void drop(struct loaded *l)
{
    free(l->raw);
    memset(l, 0, sizeof *l);
}

/* Read and parse <dir>/<repo>/<file>. Missing + optional = not present. */
static int load(struct ctx *c, struct loaded *l, const char *dir, const char *repo,
                const char *file, int optional)
{
    char path[1024];
    drop(l);
    if (ts_path(path, sizeof path, "%s/%s/%s", dir, repo, file) != 0) {
        return fail(c, TS_R_INTERNAL, "path too long: %s/%s", repo, file);
    }
    int rc = ts_read_capped(path, (size_t)c->a->limits.max_meta_bytes, &l->raw, &l->len);
    if (rc == TS_READ_MISSING) {
        return optional ? 0 : fail(c, TS_R_MISSING, "%s %s", repo, file);
    }
    if (rc == TS_READ_TOO_LARGE) {
        return fail(c, TS_R_TOO_LARGE, "%s %s", repo, file);
    }
    if (ts_meta_parse(l->raw, l->len, &l->m) != 0) {
        return fail(c, TS_R_MALFORMED, "%s %s", repo, file);
    }
    l->present = 1;
    return 0;
}

static int signed_by(struct ctx *c, const struct ts_meta *root, enum ts_role role,
                     const struct loaded *l, const char *what)
{
    if (l->m.role != role) {
        return fail(c, TS_R_WRONG_TYPE, "%s is %s metadata", what, ts_role_name(l->m.role));
    }
    if (!ts_meta_quorum_met(root, role, &l->m, l->raw)) {
        return fail(c, TS_R_SIGNATURES, "%s", what);
    }
    return 0;
}

static int not_expired(struct ctx *c, const struct ts_meta *m, const char *what)
{
    return m->expires > c->a->now ? 0 : fail(c, TS_R_EXPIRED, "%s", what);
}

/* Follow <v>.root.json files: each new root needs the old and the new root keys. */
static int rotate_root(struct ctx *c, struct repo *rp)
{
    for (int64_t step = 0; step < c->a->limits.max_root_rotations; step++) {
        char file[32], what[64];
        int64_t v = rp->root.m.version + 1;
        snprintf(file, sizeof file, "%lld.root.json", (long long)v);
        snprintf(what, sizeof what, "%s %s", rp->name, file);
        if (load(c, &rp->next_root, c->a->repo_dir, rp->name, file, 1) != 0) {
            return -1;
        }
        if (!rp->next_root.present) {
            break;
        }
        if (signed_by(c, &rp->root.m, TS_ROLE_ROOT, &rp->next_root, what) != 0 ||
            signed_by(c, &rp->next_root.m, TS_ROLE_ROOT, &rp->next_root, what) != 0) {
            return -1;
        }
        if (rp->next_root.m.version != v) {
            return fail(c, TS_R_ROLLBACK, "%s declares version %lld", what,
                        (long long)rp->next_root.m.version);
        }
        drop(&rp->root);
        rp->root = rp->next_root;
        memset(&rp->next_root, 0, sizeof rp->next_root);
    }
    char what[64];
    snprintf(what, sizeof what, "%s root", rp->name);
    return not_expired(c, &rp->root.m, what);
}

/* The file must be exactly the one the parent metadata named. */
static int matches_ref(struct ctx *c, const struct loaded *l, const struct ts_file_ref *ref,
                       const char *what)
{
    uint8_t digest[TS_SHA256_LEN];
    if ((int64_t)l->len != ref->length || ts_sha256(digest, (const uint8_t *)l->raw, l->len) != 0 ||
        !ts_bytes_equal(digest, ref->sha256, sizeof digest)) {
        return fail(c, TS_R_SNAPSHOT, "%s differs from the file its parent names", what);
    }
    return 0;
}

/* timestamp -> snapshot -> targets for one repository. */
static int check_chain(struct ctx *c, struct repo *rp)
{
    static const enum ts_role roles[TS_I_COUNT] = {TS_ROLE_TIMESTAMP, TS_ROLE_SNAPSHOT, TS_ROLE_TARGETS};
    for (int i = 0; i < TS_I_COUNT; i++) {
        char file[32], what[64];
        struct loaded *now = &rp->fresh[i], *old = &rp->trusted[i];
        snprintf(file, sizeof file, "%s.json", file_names[i]);
        snprintf(what, sizeof what, "%s %s", rp->name, file);
        if (load(c, old, c->a->trusted_dir, rp->name, file, 1) != 0 ||
            load(c, now, c->a->repo_dir, rp->name, file, 0) != 0) {
            return -1;
        }
        const struct ts_file_ref *ref = i > 0 ? &rp->fresh[i - 1].m.ref : NULL;
        if ((ref != NULL && matches_ref(c, now, ref, what) != 0) ||
            signed_by(c, &rp->root.m, roles[i], now, what) != 0) {
            return -1;
        }
        if (ref != NULL && now->m.version != ref->version) {
            return fail(c, TS_R_SNAPSHOT, "%s version %lld, parent names %lld", what,
                        (long long)now->m.version, (long long)ref->version);
        }
        if (old->present && (now->m.version < old->m.version ||
                             (i < TS_I_TARGETS && now->m.ref.version < old->m.ref.version))) {
            return fail(c, TS_R_ROLLBACK, "%s version %lld, trusted %lld", what,
                        (long long)now->m.version, (long long)old->m.version);
        }
        if (not_expired(c, &now->m, what) != 0) {
            return -1;
        }
    }
    return 0;
}

static int check_repo(struct ctx *c, struct repo *rp)
{
    if (load(c, &rp->root, c->a->trusted_dir, rp->name, "root.json", 0) != 0) {
        return -1;
    }
    if (rp->root.m.role != TS_ROLE_ROOT) {
        return fail(c, TS_R_MALFORMED, "trusted %s root.json is not root metadata", rp->name);
    }
    return (rotate_root(c, rp) == 0 && check_chain(c, rp) == 0) ? 0 : -1;
}

static const struct ts_target *find_target(const struct ts_meta *m, const char *name, const char *ecu)
{
    for (int k = 0; k < m->ntargets; k++) {
        const struct ts_target *t = &m->targets[k];
        if ((name != NULL && strcmp(t->name, name) == 0) || (ecu != NULL && strcmp(t->ecu, ecu) == 0)) {
            return t;
        }
    }
    return NULL;
}

/* Stream the image: never read more than length + 1 bytes. */
static int check_image(struct ctx *c, const struct ts_target *t)
{
    char path[1024];
    uint8_t buf[16384], digest[TS_SHA256_LEN];
    if (ts_path(path, sizeof path, "%s/image/targets/%s", c->a->repo_dir, t->name) != 0) {
        return fail(c, TS_R_INTERNAL, "path too long: %s", t->name);
    }
    FILE *f = fopen(path, "rb");
    ts_sha256_stream *s = f != NULL ? ts_sha256_open() : NULL;
    if (s == NULL) {
        if (f != NULL) {
            fclose(f);
        }
        return fail(c, f == NULL ? TS_R_MISSING : TS_R_INTERNAL, "image %s", t->name);
    }
    int64_t total = 0;
    size_t n;
    int rc = 0;
    while (rc == 0 && (n = fread(buf, 1, sizeof buf, f)) > 0) {
        total += (int64_t)n;
        if (total > t->length) {
#if defined(TS_TEST_SABOTAGE_SKIP_LENGTH)
            /* Test-only sabotage (make host-sabotage-length): hash the signed
             * prefix and silently drop the extra bytes. Never shipped. */
            if (ts_sha256_feed(s, buf, n - (size_t)(total - t->length)) != 0) {
                rc = fail(c, TS_R_INTERNAL, "hashing image %s", t->name);
            }
            total = t->length;
            break;
#else
            rc = fail(c, TS_R_LENGTH_EXCEEDED, "image %s is longer than %lld bytes", t->name,
                      (long long)t->length);
#endif
        } else if (ts_sha256_feed(s, buf, n) != 0) {
            rc = fail(c, TS_R_INTERNAL, "hashing image %s", t->name);
        }
    }
    if (rc == 0 && (ferror(f) || total < t->length)) {
        rc = fail(c, TS_R_LENGTH_SHORT, "image %s has %lld of %lld bytes", t->name,
                  (long long)total, (long long)t->length);
    }
    fclose(f);
    int hashed = ts_sha256_close(s, rc == 0 ? digest : NULL);
    if (rc == 0 && (hashed != 0 || !ts_bytes_equal(digest, t->sha256, sizeof digest))) {
        rc = fail(c, TS_R_HASH, "image %s", t->name);
    }
    return rc;
}

static int check_target(struct ctx *c)
{
    const struct ts_meta *director = &c->repo[0].fresh[TS_I_TARGETS].m;
    const struct ts_meta *image = &c->repo[1].fresh[TS_I_TARGETS].m;
    const struct ts_target *d = find_target(director, NULL, c->a->ecu);
    if (d == NULL) {
        c->r->verdict = TS_NO_UPDATE;
        snprintf(c->r->detail, sizeof c->r->detail, "director lists nothing for %s", c->a->ecu);
        return 0;
    }
    const struct ts_target *i = find_target(image, d->name, NULL);
    if (i == NULL || i->version != d->version || i->length != d->length ||
        !ts_bytes_equal(i->sha256, d->sha256, sizeof d->sha256)) {
        return fail(c, TS_R_DIRECTOR_IMAGE, "director %s does not match the image repository", d->name);
    }
    c->r->update = *d;
    if (d->version < c->a->installed_version) {
        return fail(c, TS_R_ROLLBACK, "%s version %lld, installed %lld", d->name,
                    (long long)d->version, (long long)c->a->installed_version);
    }
    if (d->version == c->a->installed_version) {
        c->r->verdict = TS_NO_UPDATE;
        snprintf(c->r->detail, sizeof c->r->detail, "%s version %lld is installed", d->name,
                 (long long)d->version);
        return 0;
    }
    if (d->length > c->a->limits.max_target_bytes) {
        return fail(c, TS_R_LENGTH_EXCEEDED, "image %s declares %lld bytes", d->name, (long long)d->length);
    }
    return check_image(c, d);
}

static int store(struct ctx *c)
{
    for (int k = 0; k < 2; k++) {
        struct repo *rp = &c->repo[k];
        const struct loaded *files[] = {&rp->root, &rp->fresh[0], &rp->fresh[1], &rp->fresh[2]};
        const char *names[] = {"root", file_names[0], file_names[1], file_names[2]};
        for (int i = 0; i < 4; i++) {
            char path[1024];
            if (ts_path(path, sizeof path, "%s/%s/%s.json", c->a->trusted_dir, rp->name, names[i]) != 0 ||
                ts_write_atomic(path, files[i]->raw, files[i]->len) != 0) {
                return fail(c, TS_R_INTERNAL, "cannot store trusted %s %s", rp->name, names[i]);
            }
        }
    }
    return 0;
}

enum ts_verdict ts_verify_update(const struct ts_verify_args *a, struct ts_verify_result *r)
{
    memset(r, 0, sizeof *r);
    r->verdict = TS_ACCEPTED;
    struct ctx *c = calloc(1, sizeof *c);
    if (c == NULL) {
        r->verdict = TS_REJECTED;
        r->reason = TS_R_INTERNAL;
        return r->verdict;
    }
    c->a = a;
    c->r = r;
    c->repo[0].name = "director";
    c->repo[1].name = "image";
    if (check_repo(c, &c->repo[0]) == 0 && check_repo(c, &c->repo[1]) == 0 &&
        check_target(c) == 0 && a->commit) {
        store(c);
    }
    for (int k = 0; k < 2; k++) {
        drop(&c->repo[k].root);
        drop(&c->repo[k].next_root);
        for (int i = 0; i < TS_I_COUNT; i++) {
            drop(&c->repo[k].fresh[i]);
            drop(&c->repo[k].trusted[i]);
        }
    }
    free(c);
    return r->verdict;
}
