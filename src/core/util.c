/* SPDX-License-Identifier: Apache-2.0 */
/* Hex text, bounded reads, crash-safe writes; see include/twinslot/util.h. */
#include "twinslot/util.h"
#include "twinslot/crash.h"

#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

void ts_hex_encode(char *out, const uint8_t *in, size_t n)
{
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < n; i++) {
        out[2 * i] = digits[in[i] >> 4];
        out[2 * i + 1] = digits[in[i] & 15];
    }
    out[2 * n] = '\0';
}

static int hex_value(char c)
{
    if (c >= '0' && c <= '9') {
        return c - '0';
    }
    if (c >= 'a' && c <= 'f') {
        return c - 'a' + 10;
    }
    return -1;
}

int ts_hex_decode(uint8_t *out, size_t n, const char *hex, size_t hex_len)
{
    if (hex_len != 2 * n) {
        return -1;
    }
    for (size_t i = 0; i < n; i++) {
        int hi = hex_value(hex[2 * i]);
        int lo = hex_value(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) {
            return -1;
        }
        out[i] = (uint8_t)(hi << 4 | lo);
    }
    return 0;
}

int ts_read_capped(const char *path, size_t cap, char **buf, size_t *len)
{
    *buf = NULL;
    *len = 0;
    FILE *f = fopen(path, "rb");
    if (f == NULL) {
        return TS_READ_MISSING;
    }
    char *data = malloc(cap + 2);
    if (data == NULL) {
        fclose(f);
        return TS_READ_MISSING;
    }
    size_t got = fread(data, 1, cap + 1, f);
    int failed = ferror(f);
    fclose(f);
    if (failed) {
        free(data);
        return TS_READ_MISSING;
    }
    if (got > cap) {
        free(data);
        return TS_READ_TOO_LARGE;
    }
    data[got] = '\0';
    *buf = data;
    *len = got;
    return TS_READ_OK;
}

static int fsync_dir_of(const char *path)
{
    char dir[1024];
    const char *slash = strrchr(path, '/');
    if (slash == NULL) {
        strcpy(dir, ".");
    } else if (ts_path(dir, sizeof dir, "%.*s", (int)(slash - path), path) != 0) {
        return -1;
    }
    int fd = open(dir[0] ? dir : "/", O_RDONLY);
    if (fd < 0) {
        return -1;
    }
    int rc = fsync(fd);
    close(fd);
    return rc;
}

static int write_all(int fd, const char *p, size_t left)
{
    while (left > 0) {
        ssize_t n = write(fd, p, left);
        if (n < 0 && errno == EINTR) {
            continue;
        }
        if (n <= 0) {
            return -1;
        }
        p += n;
        left -= (size_t)n;
    }
    return 0;
}

static const char *base_name(const char *path)
{
    const char *slash = strrchr(path, '/');
    return slash != NULL ? slash + 1 : path;
}

#if defined(TS_TEST_SABOTAGE_DIRECT_WRITE)
/* Test-only sabotage build (make host-sabotage): overwrite the file in place,
 * the way a naive writer would. tests/test_crashcut.py uses it to prove the
 * crash-cut check notices a torn file. Never built into the tools. */
int ts_write_atomic(const char *path, const void *data, size_t len)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) {
        return -1;
    }
    size_t half = len / 2;
    if (write_all(fd, data, half) != 0) {
        close(fd);
        return -1;
    }
    ts_crash_point("write", base_name(path));
    if (write_all(fd, (const char *)data + half, len - half) != 0 || close(fd) != 0) {
        return -1;
    }
    return fsync_dir_of(path);
}
#else
int ts_write_atomic(const char *path, const void *data, size_t len)
{
    char tmp[1024];
    if (ts_path(tmp, sizeof tmp, "%s.tmp", path) != 0) {
        return -1;
    }
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) {
        return -1;
    }
    if (write_all(fd, data, len) != 0 || fsync(fd) != 0) {
        close(fd);
        unlink(tmp);
        return -1;
    }
    if (close(fd) != 0) {
        unlink(tmp);
        return -1;
    }
    /* A kill here leaves path.tmp next to the old, whole file. */
    ts_crash_point("write", base_name(path));
    if (rename(tmp, path) != 0) {
        unlink(tmp);
        return -1;
    }
    return fsync_dir_of(path);
}
#endif

void ts_json_puts(const char *s)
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

int ts_path(char *out, size_t cap, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(out, cap, fmt, ap);
    va_end(ap);
    return (n < 0 || (size_t)n >= cap) ? -1 : 0;
}

int ts_parse_int(const char *s, size_t len, int64_t *out)
{
    if (len == 0 || len > 15 || (len > 1 && s[0] == '0')) {
        return -1;
    }
    int64_t v = 0;
    for (size_t i = 0; i < len; i++) {
        if (s[i] < '0' || s[i] > '9') {
            return -1;
        }
        v = v * 10 + (s[i] - '0');
    }
    *out = v;
    return 0;
}
