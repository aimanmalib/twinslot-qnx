/* SPDX-License-Identifier: Apache-2.0 */
/* "key = value" config files under config/; see include/twinslot/util.h. */
#include "twinslot/util.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>

static char *trim(char *s)
{
    while (isspace((unsigned char)*s)) {
        s++;
    }
    size_t n = strlen(s);
    while (n > 0 && isspace((unsigned char)s[n - 1])) {
        s[--n] = '\0';
    }
    return s;
}

static int find(const struct ts_conf *c, const char *key)
{
    for (int i = 0; i < c->count; i++) {
        if (strcmp(c->item[i].key, key) == 0) {
            return i;
        }
    }
    return -1;
}

static int put(struct ts_conf *c, const char *key, const char *val, int replace)
{
    int i = find(c, key);
    if (i >= 0 && !replace) {
        return -1;
    }
    if (i < 0) {
        if (c->count == TS_CONF_MAX) {
            return -1;
        }
        i = c->count++;
    }
    if (strlen(key) >= TS_CONF_KEY || strlen(val) >= TS_CONF_VAL) {
        return -1;
    }
    strcpy(c->item[i].key, key);
    strcpy(c->item[i].val, val);
    return 0;
}

int ts_conf_load(struct ts_conf *c, const char *path, char *err, size_t err_cap)
{
    memset(c, 0, sizeof *c);
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        snprintf(err, err_cap, "%s: cannot open", path);
        return -1;
    }
    char line[256];
    int lineno = 0, rc = 0;
    while (rc == 0 && fgets(line, sizeof line, f) != NULL) {
        lineno++;
        char *hash = strchr(line, '#');
        if (hash != NULL) {
            *hash = '\0';
        }
        char *text = trim(line);
        if (*text == '\0') {
            continue;
        }
        char *eq = strchr(text, '=');
        if (eq == NULL) {
            snprintf(err, err_cap, "%s:%d: expected key = value", path, lineno);
            rc = -1;
            break;
        }
        *eq = '\0';
        char *key = trim(text), *val = trim(eq + 1);
        if (*key == '\0' || put(c, key, val, 0) != 0) {
            snprintf(err, err_cap, "%s:%d: empty, repeated or too long key", path, lineno);
            rc = -1;
        }
    }
    fclose(f);
    return rc;
}

int ts_conf_set(struct ts_conf *c, const char *key, const char *val)
{
    return put(c, key, val, 1);
}

const char *ts_conf_get(const struct ts_conf *c, const char *key)
{
    int i = find(c, key);
    return i < 0 ? NULL : c->item[i].val;
}

int ts_conf_int(const struct ts_conf *c, const char *key, int64_t min, int64_t max,
                int64_t *out)
{
    const char *v = ts_conf_get(c, key);
    int64_t n;
    if (v == NULL || ts_parse_int(v, strlen(v), &n) != 0 || n < min || n > max) {
        return -1;
    }
    *out = n;
    return 0;
}
