/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Unit cases for the strict metadata parser and the config/hex helpers.
 * Driven by tests/test_verify.py:
 *   test_verify list         print every case name
 *   test_verify run <case>   run one case: prints "ok" and exits 0, or the failed check and exits 1
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "twinslot/meta.h"
#include "twinslot/util.h"

#define CHECK(cond)                                                                                \
    do {                                                                                           \
        if (!(cond)) {                                                                             \
            printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #cond);                               \
            return 1;                                                                              \
        }                                                                                          \
    } while (0)

static const char *const SIG = "{\"signer\":\"%s\",\"sig\":\"%s\"}";
static char zero_id[65], zero_sig[129];

static void init_hex(void)
{
    memset(zero_id, 'a', 64);
    memset(zero_sig, 'b', 128);
}

/* A timestamp file with the given signed object and one dummy signature. */
static int parse_timestamp(const char *signed_obj, struct ts_meta *m)
{
    char sig[300], file[2048];
    snprintf(sig, sizeof sig, SIG, zero_id, zero_sig);
    snprintf(file, sizeof file, "{\"signed\":%s,\"signatures\":[%s]}\n", signed_obj, sig);
    return ts_meta_parse(file, strlen(file), m);
}

static const char *ref_obj(void)
{
    static char buf[400];
    snprintf(buf, sizeof buf, "{\"length\":12,\"sha256\":\"%s\",\"version\":3}", zero_id);
    return buf;
}

static int timestamp_parses(void)
{
    char obj[600];
    struct ts_meta m;
    snprintf(obj, sizeof obj, "{\"_type\":\"timestamp\",\"expires\":100,\"snapshot\":%s,\"version\":7}", ref_obj());
    CHECK(parse_timestamp(obj, &m) == 0);
    CHECK(m.role == TS_ROLE_TIMESTAMP && m.version == 7 && m.expires == 100);
    CHECK(m.ref.version == 3 && m.ref.length == 12 && m.nsigs == 1);
    CHECK(m.signed_off == strlen("{\"signed\":") && m.signed_len == strlen(obj));
    return 0;
}

static int bad_signed(const char *fmt)
{
    char obj[600];
    struct ts_meta m;
    snprintf(obj, sizeof obj, fmt, ref_obj());
    return parse_timestamp(obj, &m) == 0 ? 1 : 0;
}

static int unknown_field(void)
{
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":1,\"snapshot\":%s,\"version\":1,\"x\":1}") == 0);
    return 0;
}

static int repeated_field(void)
{
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":1,\"snapshot\":%s,\"version\":1,\"version\":9}") == 0);
    return 0;
}

static int missing_field(void)
{
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"snapshot\":%s,\"version\":1}") == 0);
    return 0;
}

static int escaped_string(void)
{
    CHECK(bad_signed("{\"_type\":\"timest\\u0061mp\",\"expires\":1,\"snapshot\":%s,\"version\":1}") == 0);
    return 0;
}

static int strict_numbers(void)
{
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":01,\"snapshot\":%s,\"version\":1}") == 0);
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":-1,\"snapshot\":%s,\"version\":1}") == 0);
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":1.5,\"snapshot\":%s,\"version\":1}") == 0);
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":1,\"snapshot\":%s,\"version\":0}") == 0);
    CHECK(bad_signed("{\"_type\":\"timestamp\",\"expires\":\"1\",\"snapshot\":%s,\"version\":1}") == 0);
    return 0;
}

static int one_document_only(void)
{
    char file[2048];
    struct ts_meta m;
    snprintf(file, sizeof file, "{\"signed\":{\"_type\":\"timestamp\",\"expires\":1,\"snapshot\":%s,"
                                "\"version\":1},\"signatures\":[]}{}", ref_obj());
    CHECK(ts_meta_parse(file, strlen(file), &m) != 0);
    file[strlen(file) - 2] = '\0'; /* drop the second object: now valid */
    CHECK(ts_meta_parse(file, strlen(file), &m) == 0);
    return 0;
}

/* Root with one Ed25519 key for every role; id_override replaces the key id. */
static int parse_root(const char *id_override, struct ts_meta *m)
{
    uint8_t seed[32] = {1}, pub[32], digest[32];
    char pub_hex[65], id[65], obj[2048], file[2400], roles[1200] = "";
    if (ts_ed25519_public(pub, seed) != 0 || ts_sha256(digest, pub, sizeof pub) != 0) {
        return -2;
    }
    ts_hex_encode(pub_hex, pub, sizeof pub);
    ts_hex_encode(id, digest, sizeof digest);
    if (id_override != NULL) {
        strcpy(id, id_override);
    }
    const char *names[] = {"root", "snapshot", "targets", "timestamp"};
    for (int r = 0; r < 4; r++) {
        size_t n = strlen(roles);
        snprintf(roles + n, sizeof roles - n, "%s\"%s\":{\"keyids\":[\"%s\"],\"quorum\":1}", r ? "," : "",
                 names[r], id);
    }
    snprintf(obj, sizeof obj, "{\"_type\":\"root\",\"expires\":9,\"keys\":{\"%s\":{\"ed25519\":\"%s\"}},"
                              "\"roles\":{%s},\"version\":1}", id, pub_hex, roles);
    snprintf(file, sizeof file, "{\"signed\":%s,\"signatures\":[]}", obj);
    return ts_meta_parse(file, strlen(file), m);
}

static int root_parses(void)
{
    struct ts_meta m;
    CHECK(parse_root(NULL, &m) == 0);
    CHECK(m.role == TS_ROLE_ROOT && m.nkeys == 1 && m.roles[TS_ROLE_TARGETS].quorum == 1);
    return 0;
}

static int root_key_id_must_match_key(void)
{
    struct ts_meta m;
    CHECK(parse_root(zero_id, &m) == -1);
    return 0;
}

static int target_name_is_a_plain_file_name(void)
{
    char file[1024];
    struct ts_meta m;
    const char *names[] = {"..", "a/b", "../x", ""};
    for (int k = 0; k < 4; k++) {
        snprintf(file, sizeof file, "{\"signed\":{\"_type\":\"targets\",\"expires\":1,\"targets\":{\"%s\":"
                                    "{\"length\":1,\"sha256\":\"%s\",\"version\":1}},\"version\":1},"
                                    "\"signatures\":[]}", names[k], zero_id);
        CHECK(ts_meta_parse(file, strlen(file), &m) == -1);
    }
    snprintf(file, sizeof file, "{\"signed\":{\"_type\":\"targets\",\"expires\":1,\"targets\":{\"app-1.bin\":"
                                "{\"ecu\":\"e1\",\"length\":1,\"sha256\":\"%s\",\"version\":1}},\"version\":1},"
                                "\"signatures\":[]}", zero_id);
    CHECK(ts_meta_parse(file, strlen(file), &m) == 0);
    CHECK(m.ntargets == 1 && strcmp(m.targets[0].ecu, "e1") == 0);
    return 0;
}

static int hex_is_strict(void)
{
    uint8_t out[2];
    CHECK(ts_hex_decode(out, 2, "0aff", 4) == 0 && out[0] == 0x0a && out[1] == 0xff);
    CHECK(ts_hex_decode(out, 2, "0AFF", 4) == -1);
    CHECK(ts_hex_decode(out, 2, "0af", 3) == -1);
    CHECK(ts_hex_decode(out, 2, "0agf", 4) == -1);
    return 0;
}

static int conf_rejects_repeats(void)
{
    char path[] = "/tmp/ts-conf-XXXXXX", err[256];
    struct ts_conf c;
    int64_t v;
    FILE *f = fdopen(mkstemp(path), "w");
    CHECK(f != NULL);
    fputs("# comment\na = 5  # trailing\nb=x\n", f);
    fclose(f);
    CHECK(ts_conf_load(&c, path, err, sizeof err) == 0);
    CHECK(ts_conf_int(&c, "a", 0, 10, &v) == 0 && v == 5);
    CHECK(ts_conf_int(&c, "a", 6, 10, &v) == -1 && ts_conf_int(&c, "b", 0, 10, &v) == -1);
    f = fopen(path, "a");
    fputs("a = 6\n", f);
    fclose(f);
    CHECK(ts_conf_load(&c, path, err, sizeof err) == -1);
    remove(path);
    return 0;
}

static const struct {
    const char *name;
    int (*fn)(void);
} cases[] = {
    {"timestamp_parses", timestamp_parses},
    {"unknown_field", unknown_field},
    {"repeated_field", repeated_field},
    {"missing_field", missing_field},
    {"escaped_string", escaped_string},
    {"strict_numbers", strict_numbers},
    {"one_document_only", one_document_only},
    {"root_parses", root_parses},
    {"root_key_id_must_match_key", root_key_id_must_match_key},
    {"target_name_is_a_plain_file_name", target_name_is_a_plain_file_name},
    {"hex_is_strict", hex_is_strict},
    {"conf_rejects_repeats", conf_rejects_repeats},
};

int main(int argc, char **argv)
{
    init_hex();
    size_t n = sizeof cases / sizeof cases[0];
    if (argc == 2 && strcmp(argv[1], "list") == 0) {
        for (size_t k = 0; k < n; k++) {
            printf("%s\n", cases[k].name);
        }
        return 0;
    }
    for (size_t k = 0; argc == 3 && strcmp(argv[1], "run") == 0 && k < n; k++) {
        if (strcmp(argv[2], cases[k].name) == 0) {
            int rc = cases[k].fn();
            if (rc == 0) {
                printf("ok\n");
            }
            return rc;
        }
    }
    fprintf(stderr, "usage: test_verify list | run <case>\n");
    return 2;
}
