/* SPDX-License-Identifier: Apache-2.0 */
/*
 * The A/B slots of one device and the state file that says which slot runs.
 *
 * Device folder layout:
 *   <dev>/state                which slot is active, which is on trial
 *   <dev>/journal              only while an install is in progress
 *   <dev>/slots/{a,b}/<name>   one application image per slot
 *   <dev>/trusted/             metadata the update check trusts (verify.h)
 *
 * The state file is the single switch between slots. It is only ever replaced
 * whole (ts_write_atomic), so a crash leaves the old or the new state.
 */
#ifndef TWINSLOT_SLOTS_H
#define TWINSLOT_SLOTS_H

#include <stddef.h>
#include <stdint.h>

#include "twinslot/crypto.h"
#include "twinslot/meta.h"

struct ts_image {
    char name[TS_NAME_MAX];
    int64_t version;
    int64_t length;
    uint8_t sha256[TS_SHA256_LEN];
};

struct ts_state {
    char active;              /* 'a' or 'b' */
    struct ts_image image;    /* what the active slot holds */
    char pending;             /* 0, or the slot on trial boot */
    struct ts_image trial;    /* valid when pending != 0 */
    int64_t trial_boots;      /* trial boots started for the pending slot */
    int64_t failed_version;   /* last version rolled back after its trial, 0 = none */
};

/* One image as "<pre>.name/.version/.length/.sha256 = ..." config lines
 * (state and journal files). Return 0 or -1. */
int ts_image_text(char *out, size_t cap, const char *pre, const struct ts_image *img);
struct ts_conf;
int ts_image_load(const struct ts_conf *c, const char *pre, struct ts_image *img);

/* Read <dev>/state. Returns 0, or -1 with a reason in err (missing, torn,
 * unknown slot, bad field). */
int ts_state_load(const char *dev, struct ts_state *st, char *err, size_t err_cap);

/* Replace <dev>/state as a whole. Returns 0 or -1. */
int ts_state_save(const char *dev, const struct ts_state *st);

char ts_slot_other(char slot);

/* <dev>/slots/<slot> and <dev>/slots/<slot>/<name>. Return 0 or -1. */
int ts_slot_dir(char *out, size_t cap, const char *dev, char slot);
int ts_slot_file(char *out, size_t cap, const char *dev, char slot, const char *name);

/* Remove every file in <dev>/slots/<slot>/ (the slot that is not running). */
int ts_slot_clear(const char *dev, char slot);

/* 0 when path has exactly img->length bytes with img->sha256, else -1.
 * Never reads more than length + 1 bytes. */
int ts_image_matches(const char *path, const struct ts_image *img);

/* Copy at most cap + 1 bytes of src to dst and fsync it. A crash point sits
 * halfway through. Returns 0, or -1 (also when src is longer than cap). */
int ts_copy_capped(const char *src, const char *dst, int64_t cap);

/* New device: slots a and b, image src installed in slot a as name/version,
 * state "a active, nothing pending". Returns 0 or -1 with err. */
int ts_device_init(const char *dev, const char *src, const char *name, int64_t version,
                   char *err, size_t err_cap);

/* The resting-state promise the crash-cut test checks after every recovery:
 * state readable, nothing pending, no journal, no *.tmp or *.part left, and
 * the active slot image has exactly the length and SHA-256 the state names.
 * Returns 0, or -1 with the first broken promise in err. */
int ts_device_check(const char *dev, char *err, size_t err_cap);

#endif
