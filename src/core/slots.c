/* SPDX-License-Identifier: Apache-2.0 */
/* A/B slots and the device state file; see include/twinslot/slots.h. */
#include "twinslot/slots.h"
#include "twinslot/crash.h"
#include "twinslot/util.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define STATE_END "twinslot-state-1"

static int set_err(char *err, size_t cap, const char *msg, const char *what)
{
    snprintf(err, cap, "%s%s%s", msg, what ? ": " : "", what ? what : "");
    return -1;
}

int ts_image_load(const struct ts_conf *c, const char *pre, struct ts_image *img)
{
    char key[TS_CONF_KEY];
    const char *v;
    if (ts_path(key, sizeof key, "%s.name", pre) != 0 || (v = ts_conf_get(c, key)) == NULL ||
        strlen(v) >= sizeof img->name || v[0] == '\0' || strchr(v, '/') != NULL ||
        strcmp(v, ".") == 0 || strcmp(v, "..") == 0) {
        return -1;
    }
    strcpy(img->name, v);
    if (ts_path(key, sizeof key, "%s.version", pre) != 0 ||
        ts_conf_int(c, key, 0, INT64_C(999999999999999), &img->version) != 0 ||
        ts_path(key, sizeof key, "%s.length", pre) != 0 ||
        ts_conf_int(c, key, 0, INT64_C(999999999999999), &img->length) != 0 ||
        ts_path(key, sizeof key, "%s.sha256", pre) != 0 || (v = ts_conf_get(c, key)) == NULL) {
        return -1;
    }
    return ts_hex_decode(img->sha256, TS_SHA256_LEN, v, strlen(v));
}

static int slot_of(const char *v, char *out, int allow_none)
{
    if (v != NULL && (strcmp(v, "a") == 0 || strcmp(v, "b") == 0)) {
        *out = v[0];
        return 0;
    }
    if (allow_none && v != NULL && strcmp(v, "none") == 0) {
        *out = 0;
        return 0;
    }
    return -1;
}

int ts_state_load(const char *dev, struct ts_state *st, char *err, size_t cap)
{
    struct ts_conf c;
    char path[1024], why[256];
    memset(st, 0, sizeof *st);
    if (ts_path(path, sizeof path, "%s/state", dev) != 0) {
        return set_err(err, cap, "path too long", NULL);
    }
    if (ts_conf_load(&c, path, why, sizeof why) != 0) {
        return set_err(err, cap, "state unreadable", why);
    }
    const char *end = ts_conf_get(&c, "end");
    if (end == NULL || strcmp(end, STATE_END) != 0) {
        return set_err(err, cap, "state torn", "no end marker");
    }
    if (slot_of(ts_conf_get(&c, "active"), &st->active, 0) != 0 ||
        ts_image_load(&c, "active", &st->image) != 0) {
        return set_err(err, cap, "state bad field", "active");
    }
    if (slot_of(ts_conf_get(&c, "pending"), &st->pending, 1) != 0 ||
        (st->pending != 0 && (st->pending == st->active || ts_image_load(&c, "trial", &st->trial) != 0))) {
        return set_err(err, cap, "state bad field", "pending");
    }
    if (ts_conf_int(&c, "trial_boots", 0, 1000, &st->trial_boots) != 0 ||
        ts_conf_int(&c, "failed_version", 0, INT64_C(999999999999999), &st->failed_version) != 0) {
        return set_err(err, cap, "state bad field", "trial_boots/failed_version");
    }
    return 0;
}

int ts_image_text(char *out, size_t cap, const char *pre, const struct ts_image *img)
{
    char hex[2 * TS_SHA256_LEN + 1];
    ts_hex_encode(hex, img->sha256, TS_SHA256_LEN);
    return ts_path(out, cap, "%s.name = %s\n%s.version = %lld\n%s.length = %lld\n%s.sha256 = %s\n",
                   pre, img->name, pre, (long long)img->version, pre, (long long)img->length,
                   pre, hex);
}

int ts_state_save(const char *dev, const struct ts_state *st)
{
    char path[1024], act[512], trial[512] = "", text[1400];
    char pend[2] = {st->pending, 0};
    if (ts_path(path, sizeof path, "%s/state", dev) != 0 ||
        ts_image_text(act, sizeof act, "active", &st->image) != 0 ||
        (st->pending != 0 && ts_image_text(trial, sizeof trial, "trial", &st->trial) != 0) ||
        ts_path(text, sizeof text,
                "# twinslot device state. Replaced whole by the installer; do not edit.\n"
                "active = %c\n%spending = %s\n%strial_boots = %lld\nfailed_version = %lld\n"
                "end = " STATE_END "\n",
                st->active, act, st->pending ? pend : "none", trial, (long long)st->trial_boots,
                (long long)st->failed_version) != 0) {
        return -1;
    }
    return ts_write_atomic(path, text, strlen(text));
}

char ts_slot_other(char slot)
{
    return slot == 'a' ? 'b' : 'a';
}

int ts_slot_dir(char *out, size_t cap, const char *dev, char slot)
{
    return ts_path(out, cap, "%s/slots/%c", dev, slot);
}

int ts_slot_file(char *out, size_t cap, const char *dev, char slot, const char *name)
{
    return ts_path(out, cap, "%s/slots/%c/%s", dev, slot, name);
}

int ts_slot_clear(const char *dev, char slot)
{
    char dir[1024], path[1300];
    if (ts_slot_dir(dir, sizeof dir, dev, slot) != 0) {
        return -1;
    }
    DIR *d = opendir(dir);
    if (d == NULL) {
        return -1;
    }
    int rc = 0;
    struct dirent *e;
    while ((e = readdir(d)) != NULL) {
        if (strcmp(e->d_name, ".") == 0 || strcmp(e->d_name, "..") == 0) {
            continue;
        }
        if (ts_path(path, sizeof path, "%s/%s", dir, e->d_name) != 0 || unlink(path) != 0) {
            rc = -1;
        }
    }
    closedir(d);
    return rc;
}

int ts_image_matches(const char *path, const struct ts_image *img)
{
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        return -1;
    }
    ts_sha256_stream *s = ts_sha256_open();
    uint8_t buf[8192], got[TS_SHA256_LEN];
    int64_t total = 0;
    ssize_t n;
    int rc = s == NULL ? -1 : 0;
    while (rc == 0 && (n = read(fd, buf, sizeof buf)) != 0) {
        if (n < 0) {
            rc = errno == EINTR ? 0 : -1;
            continue;
        }
        total += n;
        if (total > img->length || ts_sha256_feed(s, buf, (size_t)n) != 0) {
            rc = -1;
        }
    }
    close(fd);
    if (s != NULL && ts_sha256_close(s, got) != 0) {
        rc = -1;
    }
    if (rc != 0 || total != img->length || memcmp(got, img->sha256, TS_SHA256_LEN) != 0) {
        return -1;
    }
    return 0;
}

int ts_copy_capped(const char *src, const char *dst, int64_t cap)
{
    int in = open(src, O_RDONLY);
    if (in < 0) {
        return -1;
    }
    int out = open(dst, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out < 0) {
        close(in);
        return -1;
    }
    uint8_t buf[8192];
    int64_t total = 0;
    int rc = 0, marked = 0;
    ssize_t n;
    while (rc == 0 && (n = read(in, buf, sizeof buf)) != 0) {
        if (n < 0) {
            rc = errno == EINTR ? 0 : -1;
            continue;
        }
        total += n;
        size_t half = (size_t)n / 2;
        if (total > cap || write(out, buf, half) != (ssize_t)half) {
            rc = -1;
            continue;
        }
        if (!marked) {
            /* A kill here leaves a half-written copy in the spare slot. */
            ts_crash_point("copy", "half written");
            marked = 1;
        }
        if (write(out, buf + half, (size_t)n - half) != n - (ssize_t)half) {
            rc = -1;
        }
    }
    close(in);
    if (fsync(out) != 0) {
        rc = -1;
    }
    if (close(out) != 0) {
        rc = -1;
    }
    return rc;
}

int ts_device_init(const char *dev, const char *src, const char *name, int64_t version,
                   char *err, size_t cap)
{
    char path[1024];
    struct ts_state st;
    memset(&st, 0, sizeof st);
    st.active = 'a';
    st.image.version = version;
    if (strlen(name) >= sizeof st.image.name) {
        return set_err(err, cap, "image name too long", name);
    }
    strcpy(st.image.name, name);
    for (int i = 0; i < 4; i++) {
        int bad = i == 0 ? ts_path(path, sizeof path, "%s", dev)
                : i == 1 ? ts_path(path, sizeof path, "%s/slots", dev)
                         : ts_slot_dir(path, sizeof path, dev, "ab"[i - 2]);
        if (bad != 0 || (mkdir(path, 0755) != 0 && errno != EEXIST)) {
            return set_err(err, cap, "cannot create slot folder", path);
        }
    }
    if (ts_slot_file(path, sizeof path, dev, 'a', name) != 0 ||
        ts_copy_capped(src, path, INT64_C(1) << 40) != 0) {
        return set_err(err, cap, "cannot copy image", src);
    }
    char *buf;
    size_t len;
    if (ts_read_capped(path, (size_t)1 << 30, &buf, &len) != TS_READ_OK) {
        return set_err(err, cap, "cannot read image", path);
    }
    st.image.length = (int64_t)len;
    int rc = ts_sha256(st.image.sha256, (const uint8_t *)buf, len);
    free(buf);
    if (rc != 0 || ts_state_save(dev, &st) != 0) {
        return set_err(err, cap, "cannot write state", dev);
    }
    return 0;
}

static int stray_in(const char *dir, char *err, size_t cap)
{
    DIR *d = opendir(dir);
    if (d == NULL) {
        return set_err(err, cap, "missing folder", dir);
    }
    struct dirent *e;
    int rc = 0;
    while (rc == 0 && (e = readdir(d)) != NULL) {
        size_t n = strlen(e->d_name);
        if ((n > 4 && strcmp(e->d_name + n - 4, ".tmp") == 0) ||
            (n > 5 && strcmp(e->d_name + n - 5, ".part") == 0)) {
            rc = set_err(err, cap, "leftover file", e->d_name);
        }
    }
    closedir(d);
    return rc;
}

int ts_device_check(const char *dev, char *err, size_t cap)
{
    struct ts_state st;
    char path[1024];
    if (ts_state_load(dev, &st, err, cap) != 0) {
        return -1;
    }
    if (st.pending != 0) {
        return set_err(err, cap, "trial boot still pending", NULL);
    }
    if (ts_path(path, sizeof path, "%s/journal", dev) != 0 || access(path, F_OK) == 0) {
        return set_err(err, cap, "journal left behind", NULL);
    }
    if (stray_in(dev, err, cap) != 0) {
        return -1;
    }
    for (int i = 0; i < 2; i++) {
        if (ts_slot_dir(path, sizeof path, dev, "ab"[i]) != 0 || stray_in(path, err, cap) != 0) {
            return -1;
        }
    }
    if (ts_slot_file(path, sizeof path, dev, st.active, st.image.name) != 0 ||
        ts_image_matches(path, &st.image) != 0) {
        return set_err(err, cap, "active slot image does not match state", st.image.name);
    }
    return 0;
}
