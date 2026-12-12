/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-repo: publish a TEST update repository (Director + Image) for twinslot.
 *
 *   ts-repo keygen LABEL
 *   ts-repo publish --conf config/release.conf --image FILE --out DIR [key=value ...]
 *
 * Every key is a TEST KEY derived from a public label:
 *   seed = SHA-256("twinslot TEST KEY, do not use in a vehicle: " + label)
 * so anyone can rebuild the same repository byte for byte, and nobody should
 * ever trust these keys. Release values (versions, lifetimes, key counts,
 * quorums, publish clock) come from the config file; key=value arguments
 * override single values, which is how scripts/make-attacks.sh builds attacks.
 */
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "twinslot/crypto.h"
#include "twinslot/util.h"

#define TEST_KEY_TAG "twinslot TEST KEY, do not use in a vehicle: "

static const char *const roles[] = {"root", "snapshot", "targets", "timestamp"};
enum { R_ROOT, R_SNAPSHOT, R_TARGETS, R_TIMESTAMP, R_COUNT };

struct buf {
    char *p;
    size_t len, cap;
};

static void die(const char *fmt, ...) __attribute__((format(printf, 1, 2), noreturn));

static void die(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fputs("ts-repo: ", stderr);
    vfprintf(stderr, fmt, ap);
    fputc('\n', stderr);
    va_end(ap);
    exit(2);
}

static void put(struct buf *b, const char *fmt, ...) __attribute__((format(printf, 2, 3)));

static void put(struct buf *b, const char *fmt, ...)
{
    for (;;) {
        va_list ap;
        va_start(ap, fmt);
        int n = vsnprintf(b->p ? b->p + b->len : NULL, b->p ? b->cap - b->len : 0, fmt, ap);
        va_end(ap);
        if (n < 0) {
            die("format error");
        }
        if (b->p != NULL && b->len + (size_t)n < b->cap) {
            b->len += (size_t)n;
            return;
        }
        b->cap = (b->cap + (size_t)n + 1) * 2;
        b->p = realloc(b->p, b->cap);
        if (b->p == NULL) {
            die("out of memory");
        }
    }
}

struct key {
    uint8_t seed[TS_ED25519_SEED_LEN];
    char id[2 * TS_SHA256_LEN + 1];
    char pub[2 * TS_ED25519_PUBLIC_LEN + 1];
};

static void derive(struct key *k, const char *label)
{
    struct buf tag = {0};
    uint8_t pub[TS_ED25519_PUBLIC_LEN], digest[TS_SHA256_LEN];
    put(&tag, "%s%s", TEST_KEY_TAG, label);
    if (ts_sha256(k->seed, (const uint8_t *)tag.p, tag.len) != 0 || ts_ed25519_public(pub, k->seed) != 0 ||
        ts_sha256(digest, pub, sizeof pub) != 0) {
        die("crypto library failed");
    }
    free(tag.p);
    ts_hex_encode(k->pub, pub, sizeof pub);
    ts_hex_encode(k->id, digest, sizeof digest);
}

struct release {
    struct ts_conf c;
    const char *prefix, *app, *ecu, *image, *director_image, *out;
    int64_t meta_version, release_version, root_version, issued, expires, root_expires, cross_sign;
};

static int64_t need_int(const struct ts_conf *c, const char *key)
{
    int64_t v;
    if (ts_conf_int(c, key, 0, INT64_C(999999999999999), &v) != 0) {
        die("config: %s missing or not a whole number", key);
    }
    return v;
}

/* <repo>.<role>.<field>, falling back to <field>. */
static int64_t role_int(const struct release *r, const char *repo, int role, const char *field)
{
    char key[TS_CONF_KEY];
    snprintf(key, sizeof key, "%s.%s.%s", repo, roles[role], field);
    if (ts_conf_get(&r->c, key) != NULL) {
        return need_int(&r->c, key);
    }
    return strcmp(field, "signers") == 0 ? role_int(r, repo, role, "keys") : need_int(&r->c, field);
}

static void role_key(const struct release *r, const char *repo, int role, int64_t gen, int64_t i,
                     struct key *k)
{
    char label[160];
    snprintf(label, sizeof label, "%s/%s/%s/g%lld/%lld", r->prefix, repo, roles[role], (long long)gen,
             (long long)i);
    derive(k, label);
}

/* Append {"signer":..,"sig":..} entries for the first `count` keys of a role. */
static void sign_with(const struct release *r, struct buf *sigs, const struct buf *body,
                      const char *repo, int role, int64_t gen, int64_t count)
{
    for (int64_t i = 1; i <= count; i++) {
        struct key k;
        uint8_t sig[TS_ED25519_SIG_LEN];
        char hex[2 * TS_ED25519_SIG_LEN + 1];
        role_key(r, repo, role, gen, i, &k);
        if (ts_ed25519_sign(sig, k.seed, (const uint8_t *)body->p, body->len) != 0) {
            die("signing failed");
        }
        ts_wipe(k.seed, sizeof k.seed);
        ts_hex_encode(hex, sig, sizeof sig);
        put(sigs, "%s{\"signer\":\"%s\",\"sig\":\"%s\"}", sigs->len ? "," : "", k.id, hex);
    }
}

static void write_file(const char *dir, const char *name, const char *data, size_t len)
{
    char path[1024];
    if (ts_path(path, sizeof path, "%s/%s", dir, name) != 0 || ts_write_atomic(path, data, len) != 0) {
        die("cannot write %s/%s: %s", dir, name, strerror(errno));
    }
}

/* Write {"signed":..,"signatures":[..]}; the whole file is left in f. */
static void envelope(const char *dir, const char *name, const struct buf *body, const struct buf *sigs,
                     struct buf *f)
{
    f->len = 0;
    put(f, "{\"signed\":%s,\"signatures\":[%s]}\n", body->p, sigs->p ? sigs->p : "");
    write_file(dir, name, f->p, f->len);
}

static void make_dir(const char *path)
{
    if (mkdir(path, 0755) != 0 && errno != EEXIST) {
        die("cannot create %s: %s", path, strerror(errno));
    }
}

static int64_t key_gen(int role, int64_t root_gen)
{
    return role == R_ROOT ? root_gen : 1;
}

static void publish_root(const struct release *r, const char *repo, const char *dir, int64_t gen,
                         struct buf *body)
{
    struct buf sigs = {0}, f = {0};
    body->len = 0;
    put(body, "{\"_type\":\"root\",\"expires\":%lld,\"keys\":{", (long long)(r->issued + r->root_expires));
    for (int role = 0, first = 1; role < R_COUNT; role++) {
        for (int64_t i = 1; i <= role_int(r, repo, role, "keys"); i++, first = 0) {
            struct key k;
            role_key(r, repo, role, key_gen(role, gen), i, &k);
            put(body, "%s\"%s\":{\"ed25519\":\"%s\"}", first ? "" : ",", k.id, k.pub);
        }
    }
    put(body, "},\"roles\":{");
    for (int role = 0; role < R_COUNT; role++) {
        put(body, "%s\"%s\":{\"keyids\":[", role ? "," : "", roles[role]);
        for (int64_t i = 1; i <= role_int(r, repo, role, "keys"); i++) {
            struct key k;
            role_key(r, repo, role, key_gen(role, gen), i, &k);
            put(body, "%s\"%s\"", i > 1 ? "," : "", k.id);
        }
        put(body, "],\"quorum\":%lld}", (long long)role_int(r, repo, role, "quorum"));
    }
    put(body, "},\"version\":%lld}", (long long)gen);
    if (gen > 1 && r->cross_sign) {
        sign_with(r, &sigs, body, repo, R_ROOT, gen - 1, role_int(r, repo, R_ROOT, "signers"));
    }
    sign_with(r, &sigs, body, repo, R_ROOT, gen, role_int(r, repo, R_ROOT, "signers"));
    char name[32];
    snprintf(name, sizeof name, "%lld.root.json", (long long)gen);
    envelope(dir, name, body, &sigs, &f);
    if (gen == r->root_version) {
        envelope(dir, "root.json", body, &sigs, &f);
    }
    free(sigs.p);
    free(f.p);
}

/* Write one role file; on return `last` holds the whole file (for the parent's hash). */
static void publish_role(const struct release *r, const char *repo, const char *dir, int role,
                         const struct buf *body, struct buf *last)
{
    struct buf sigs = {0};
    sign_with(r, &sigs, body, repo, role, 1, role_int(r, repo, role, "signers"));
    char name[32];
    snprintf(name, sizeof name, "%s.json", roles[role]);
    envelope(dir, name, body, &sigs, last);
    free(sigs.p);
}

static void file_digest(const char *path, size_t *len, char hex[2 * TS_SHA256_LEN + 1])
{
    char *data;
    uint8_t digest[TS_SHA256_LEN];
    if (ts_read_capped(path, (size_t)1 << 30, &data, len) != TS_READ_OK ||
        ts_sha256(digest, (const uint8_t *)data, *len) != 0) {
        die("cannot read image %s", path);
    }
    ts_hex_encode(hex, digest, sizeof digest);
    free(data);
}

static void publish_repo(const struct release *r, const char *repo)
{
    char dir[1024], hex[2 * TS_SHA256_LEN + 1];
    struct buf body = {0}, last = {0};
    size_t len;
    long long expires = (long long)(r->issued + r->expires), mv = (long long)r->meta_version;
    if (ts_path(dir, sizeof dir, "%s/%s", r->out, repo) != 0) {
        die("path too long");
    }
    make_dir(dir);
    for (int64_t gen = 1; gen <= r->root_version; gen++) {
        publish_root(r, repo, dir, gen, &body);
    }
    int director = strcmp(repo, "director") == 0;
    file_digest(director ? r->director_image : r->image, &len, hex);
    body.len = 0;
    put(&body, "{\"_type\":\"targets\",\"expires\":%lld,\"targets\":{\"%s\":{%s%s%s\"length\":%zu,"
               "\"sha256\":\"%s\",\"version\":%lld}},\"version\":%lld}",
        expires, r->app, director ? "\"ecu\":\"" : "", director ? r->ecu : "", director ? "\"," : "",
        len, hex, (long long)r->release_version, mv);
    publish_role(r, repo, dir, R_TARGETS, &body, &last);
    for (int role = R_SNAPSHOT, child = R_TARGETS; role <= R_TIMESTAMP; role += 2, child = R_SNAPSHOT) {
        uint8_t digest[TS_SHA256_LEN];
        if (ts_sha256(digest, (const uint8_t *)last.p, last.len) != 0) {
            die("hash failed");
        }
        ts_hex_encode(hex, digest, sizeof digest);
        body.len = 0;
        put(&body, "{\"_type\":\"%s\",\"expires\":%lld,\"%s\":{\"length\":%zu,\"sha256\":\"%s\","
                   "\"version\":%lld},\"version\":%lld}",
            roles[role], expires, roles[child], last.len, hex, mv, mv);
        publish_role(r, repo, dir, role, &body, &last);
    }
    free(body.p);
    free(last.p);
}

static void copy_image(const struct release *r)
{
    char dir[1024], *data;
    size_t len;
    if (ts_path(dir, sizeof dir, "%s/image/targets", r->out) != 0 ||
        ts_read_capped(r->image, (size_t)1 << 30, &data, &len) != TS_READ_OK) {
        die("cannot read image %s", r->image);
    }
    make_dir(dir);
    write_file(dir, r->app, data, len);
    free(data);
}

static int publish(int argc, char **argv)
{
    struct release r;
    const char *conf = NULL;
    char err[256];
    memset(&r, 0, sizeof r);
    for (int i = 0; i < argc; i++) {
        if (strcmp(argv[i], "--conf") == 0 && i + 1 < argc) {
            conf = argv[++i];
        } else if (strcmp(argv[i], "--image") == 0 && i + 1 < argc) {
            r.image = argv[++i];
        } else if (strcmp(argv[i], "--out") == 0 && i + 1 < argc) {
            r.out = argv[++i];
        } else if (strchr(argv[i], '=') == NULL) {
            die("unknown argument %s", argv[i]);
        }
    }
    if (conf == NULL || r.image == NULL || r.out == NULL) {
        die("publish needs --conf, --image and --out");
    }
    if (ts_conf_load(&r.c, conf, err, sizeof err) != 0) {
        die("%s", err);
    }
    for (int i = 0; i < argc; i++) { /* key=value overrides, applied after the file */
        char key[TS_CONF_KEY];
        const char *eq = strchr(argv[i], '=');
        if (eq != NULL && argv[i][0] != '-') {
            snprintf(key, sizeof key, "%.*s", (int)(eq - argv[i]), argv[i]);
            if (ts_conf_set(&r.c, key, eq + 1) != 0) {
                die("bad override %s", argv[i]);
            }
        }
    }
    r.prefix = ts_conf_get(&r.c, "key_prefix");
    r.app = ts_conf_get(&r.c, "app");
    r.ecu = ts_conf_get(&r.c, "ecu");
    r.director_image = ts_conf_get(&r.c, "director_image") ? ts_conf_get(&r.c, "director_image") : r.image;
    if (r.prefix == NULL || r.app == NULL || r.ecu == NULL) {
        die("config needs key_prefix, app and ecu");
    }
    r.meta_version = need_int(&r.c, "meta_version");
    r.release_version = need_int(&r.c, "release_version");
    r.root_version = need_int(&r.c, "root_version");
    r.issued = need_int(&r.c, "issued_at");
    r.expires = need_int(&r.c, "expires_after");
    r.root_expires = need_int(&r.c, "root_expires_after");
    r.cross_sign = need_int(&r.c, "root_cross_sign");
    make_dir(r.out);
    publish_repo(&r, "director");
    publish_repo(&r, "image");
    copy_image(&r);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && strcmp(argv[1], "keygen") == 0) {
        struct key k;
        derive(&k, argv[2]);
        ts_wipe(k.seed, sizeof k.seed);
        printf("TEST KEY, do not use in a vehicle\nlabel   %s\nkey id  %s\npublic  %s\n", argv[2], k.id, k.pub);
        return 0;
    }
    if (argc >= 2 && strcmp(argv[1], "publish") == 0) {
        return publish(argc - 2, argv + 2);
    }
    fprintf(stderr, "usage: ts-repo keygen LABEL\n"
                    "       ts-repo publish --conf FILE --image FILE --out DIR [key=value ...]\n");
    return 2;
}
