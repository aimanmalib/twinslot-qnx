/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Small helpers shared by the core, the tools and the tests: hex text,
 * bounded file reads, crash-safe file writes and the key = value config files
 * under config/. Values that may change (limits, versions, lifetimes) live in
 * those files; code reads them and never carries its own copy.
 */
#ifndef TWINSLOT_UTIL_H
#define TWINSLOT_UTIL_H

#include <stddef.h>
#include <stdint.h>

/* Lower-case hex of in[0..n) into out (2n + 1 bytes, NUL terminated). */
void ts_hex_encode(char *out, const uint8_t *in, size_t n);

/* Decode exactly 2n lower-case hex digits. Returns 0, or -1 on any other input. */
int ts_hex_decode(uint8_t *out, size_t n, const char *hex, size_t hex_len);

enum ts_read_status {
    TS_READ_OK = 0,
    TS_READ_MISSING = -1, /* cannot open or read */
    TS_READ_TOO_LARGE = -2 /* more than cap bytes */
};

/* Read a whole file of at most cap bytes into a fresh malloc'd buffer that
 * also gets a terminating NUL. Never reads more than cap + 1 bytes. */
int ts_read_capped(const char *path, size_t cap, char **buf, size_t *len);

/* Replace path with data so that a crash leaves either the old or the new
 * file, never a mix: write path.tmp, fsync, rename, fsync the folder. */
int ts_write_atomic(const char *path, const void *data, size_t len);

/* Print s to stdout as the inside of a JSON string: quote and backslash are
 * escaped, control characters dropped. */
void ts_json_puts(const char *s);

/* snprintf into a fixed buffer; returns 0, or -1 when the text was cut. */
int ts_path(char *out, size_t cap, const char *fmt, ...)
    __attribute__((format(printf, 3, 4)));

#define TS_CONF_MAX 64
#define TS_CONF_KEY 48
#define TS_CONF_VAL 160

struct ts_conf {
    int count;
    struct {
        char key[TS_CONF_KEY];
        char val[TS_CONF_VAL];
    } item[TS_CONF_MAX];
};

/* Load "key = value" lines; '#' starts a comment. A repeated key is an error.
 * Returns 0, or -1 with a message in err. */
int ts_conf_load(struct ts_conf *c, const char *path, char *err, size_t err_cap);

/* Set or replace one key (command-line overrides). Returns 0 or -1. */
int ts_conf_set(struct ts_conf *c, const char *key, const char *val);

/* Value for key, or NULL. */
const char *ts_conf_get(const struct ts_conf *c, const char *key);

/* Decimal integer in [min, max]. Returns 0, or -1 when missing or invalid. */
int ts_conf_int(const struct ts_conf *c, const char *key, int64_t min, int64_t max,
                int64_t *out);

/* Strict decimal parse of s[0..len): digits only, no sign, no leading zero
 * unless the value is 0, at most 15 digits. Returns 0 or -1. */
int ts_parse_int(const char *s, size_t len, int64_t *out);

#endif
