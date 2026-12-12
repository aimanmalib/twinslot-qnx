/* SPDX-License-Identifier: Apache-2.0 */
/* The A/B installer and its journal; see include/twinslot/install.h. */
#include "twinslot/install.h"
#include "twinslot/crash.h"
#include "twinslot/util.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define JOURNAL_END "twinslot-journal-1"

/* Journal steps: the last step whose result is durable. */
enum { J_BEGIN = 2, J_CLEARED = 3, J_PLACED = 6, J_TRUSTED = 7 };

struct job {
    const struct ts_install_args *a;
    struct ts_install_result *r;
    struct ts_state st;
    char slot;              /* spare slot being written */
    struct ts_image img;    /* the update */
};

static void say(struct job *j, const char *step, const char *fmt, ...)
    __attribute__((format(printf, 3, 4)));

static void say(struct job *j, const char *step, const char *fmt, ...)
{
    char text[256];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(text, sizeof text, fmt, ap);
    va_end(ap);
    if (j->a->log != NULL) {
        j->a->log(j->a->ctx, step, text);
    }
}

static enum ts_outcome done(struct job *j, enum ts_outcome o, const char *fmt, ...)
    __attribute__((format(printf, 3, 4)));

static enum ts_outcome done(struct job *j, enum ts_outcome o, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(j->r->detail, sizeof j->r->detail, fmt, ap);
    va_end(ap);
    j->r->outcome = o;
    j->r->image = j->img;
    say(j, "outcome", "%s: %s", ts_outcome_name(o), j->r->detail);
    return o;
}

static int journal_path(struct job *j, char *out, size_t cap)
{
    return ts_path(out, cap, "%s/journal", j->a->dev);
}

static int journal_save(struct job *j, int step)
{
    char path[1024], img[512], text[800];
    if (journal_path(j, path, sizeof path) != 0 ||
        ts_image_text(img, sizeof img, "target", &j->img) != 0 ||
        ts_path(text, sizeof text,
                "# twinslot install journal. Present only while an install runs.\n"
                "step = %d\nslot = %c\n%send = " JOURNAL_END "\n", step, j->slot, img) != 0) {
        return -1;
    }
    if (ts_write_atomic(path, text, strlen(text)) != 0) {
        return -1;
    }
    say(j, "journal", "step %d durable", step);
    return 0;
}

/* 1 = journal read, 0 = no journal, -1 = unreadable */
static int journal_load(struct job *j, int64_t *step)
{
    char path[1024], why[200];
    struct ts_conf c;
    if (journal_path(j, path, sizeof path) != 0) {
        return -1;
    }
    if (access(path, F_OK) != 0) {
        return 0;
    }
    const char *slot, *end;
    if (ts_conf_load(&c, path, why, sizeof why) != 0 || (end = ts_conf_get(&c, "end")) == NULL ||
        strcmp(end, JOURNAL_END) != 0 || ts_conf_int(&c, "step", J_BEGIN, J_TRUSTED, step) != 0 ||
        (slot = ts_conf_get(&c, "slot")) == NULL || (strcmp(slot, "a") != 0 && strcmp(slot, "b") != 0) ||
        ts_image_load(&c, "target", &j->img) != 0) {
        return -1;
    }
    j->slot = slot[0];
    return 1;
}

static int journal_drop(struct job *j)
{
    char path[1024];
    ts_crash_point("close", "journal");
    if (journal_path(j, path, sizeof path) != 0 || (unlink(path) != 0 && access(path, F_OK) == 0)) {
        return -1;
    }
    return 0;
}

static void verify_args(struct job *j, struct ts_verify_args *v, char *trusted, size_t cap, int commit)
{
    memset(v, 0, sizeof *v);
    ts_path(trusted, cap, "%s/trusted", j->a->dev);
    v->trusted_dir = trusted;
    v->repo_dir = j->a->repo_dir;
    v->ecu = j->a->ecu;
    v->now = j->a->now;
    v->installed_version = j->st.image.version;
    v->limits = j->a->limits;
    v->commit = commit;
}

/* Undo a refused install: the spare slot is emptied, the journal removed. */
static enum ts_outcome refuse(struct job *j, const char *why)
{
    if (ts_slot_clear(j->a->dev, j->slot) != 0 || journal_drop(j) != 0) {
        return done(j, TS_INST_ERROR, "cannot undo refused install (%s)", why);
    }
    return done(j, TS_INST_REJECTED, "%s", why);
}

static enum ts_outcome trial(struct job *j);

/* Step 8: from here on the state file decides. */
static enum ts_outcome pending(struct job *j)
{
    j->st.pending = j->slot;
    j->st.trial = j->img;
    j->st.trial_boots = 0;
    if (ts_state_save(j->a->dev, &j->st) != 0) {
        return done(j, TS_INST_ERROR, "cannot write state");
    }
    say(j, "pending", "slot %c on trial", j->slot);
    return trial(j);
}

/* Step 7: store the checked metadata as trusted (idempotent on resume). */
static enum ts_outcome trust(struct job *j)
{
    struct ts_verify_args v;
    struct ts_verify_result vr;
    char trusted[1024];
    verify_args(j, &v, trusted, sizeof trusted, 1);
    if (ts_verify_update(&v, &vr) != TS_ACCEPTED || vr.update.version != j->img.version ||
        vr.update.length != j->img.length ||
        memcmp(vr.update.sha256, j->img.sha256, TS_SHA256_LEN) != 0) {
        return refuse(j, "update changed or no longer valid while installing");
    }
    say(j, "trust", "metadata stored as trusted");
    if (journal_save(j, J_TRUSTED) != 0) {
        return done(j, TS_INST_ERROR, "cannot write journal");
    }
    return pending(j);
}

/* Steps 3-6, then on. Safe to redo: only the spare slot is written. */
static enum ts_outcome from_clear(struct job *j)
{
    char src[1024], part[1024], dst[1024];
    if (ts_slot_clear(j->a->dev, j->slot) != 0) {
        return done(j, TS_INST_ERROR, "cannot clear slot %c", j->slot);
    }
    ts_crash_point("clear", "spare slot emptied");
    if (journal_save(j, J_CLEARED) != 0) {
        return done(j, TS_INST_ERROR, "cannot write journal");
    }
    if (ts_path(src, sizeof src, "%s/image/targets/%s", j->a->repo_dir, j->img.name) != 0 ||
        ts_slot_file(dst, sizeof dst, j->a->dev, j->slot, j->img.name) != 0 ||
        ts_path(part, sizeof part, "%s.part", dst) != 0) {
        return done(j, TS_INST_ERROR, "path too long");
    }
    if (ts_copy_capped(src, part, j->img.length) != 0) {
        return refuse(j, "image could not be copied within its signed length");
    }
    say(j, "copy", "%s -> slot %c", j->img.name, j->slot);
    ts_crash_point("re-hash", "copy written");
    if (ts_image_matches(part, &j->img) != 0) {
        return refuse(j, "copied image does not match its signed SHA-256");
    }
    say(j, "re-hash", "copy matches signed length and SHA-256");
    if (rename(part, dst) != 0) {
        return done(j, TS_INST_ERROR, "cannot place image");
    }
    ts_crash_point("place", "image renamed");
    if (journal_save(j, J_PLACED) != 0) {
        return done(j, TS_INST_ERROR, "cannot write journal");
    }
    return trust(j);
}

/* Steps 9-11. */
static enum ts_outcome trial(struct job *j)
{
    char path[1024];
    struct ts_state *st = &j->st;
    j->img = st->trial;
    j->slot = st->pending;
    int ok = 0;
    if (st->trial_boots >= j->a->trial_boots) {
        say(j, "trial", "%lld of %lld trial boots used", (long long)st->trial_boots,
            (long long)j->a->trial_boots);
    } else {
        st->trial_boots++;
        if (ts_state_save(j->a->dev, st) != 0) {
            return done(j, TS_INST_ERROR, "cannot write state");
        }
        say(j, "trial", "boot %lld of %lld from slot %c", (long long)st->trial_boots,
            (long long)j->a->trial_boots, j->slot);
        ts_crash_point("trial", "new slot booting");
        ok = ts_slot_file(path, sizeof path, j->a->dev, j->slot, j->img.name) == 0 &&
             ts_image_matches(path, &j->img) == 0 && j->a->trial(j->a->ctx, path, &j->img) == 1;
    }
    enum ts_outcome o;
    if (ok) {
        st->active = st->pending;
        st->image = st->trial;
        o = TS_INST_COMMITTED;
    } else {
        st->failed_version = st->trial.version;
        o = TS_INST_ROLLED_BACK;
    }
    st->pending = 0;
    st->trial_boots = 0;
    memset(&st->trial, 0, sizeof st->trial);
    if (ts_state_save(j->a->dev, st) != 0) {
        return done(j, TS_INST_ERROR, "cannot write state");
    }
    say(j, "switch", "slot %c active", st->active);
    if (journal_drop(j) != 0) {
        return done(j, TS_INST_ERROR, "cannot remove journal");
    }
    return done(j, o, "slot %c runs version %lld", st->active, (long long)st->image.version);
}

static int start(struct job *j, const struct ts_install_args *a, struct ts_install_result *r)
{
    char err[200];
    memset(r, 0, sizeof *r);
    memset(j, 0, sizeof *j);
    j->a = a;
    j->r = r;
    if (ts_state_load(a->dev, &j->st, err, sizeof err) != 0) {
        done(j, TS_INST_ERROR, "%s", err);
        return -1;
    }
    return 0;
}

enum ts_outcome ts_install_update(const struct ts_install_args *a, struct ts_install_result *r)
{
    struct job j;
    int64_t step;
    if (start(&j, a, r) != 0) {
        return r->outcome;
    }
    if (j.st.pending != 0 || journal_load(&j, &step) != 0) {
        memset(&j.img, 0, sizeof j.img);
        return done(&j, TS_INST_ERROR, "busy: an install is in progress, resume it first");
    }
    struct ts_verify_args v;
    char trusted[1024];
    verify_args(&j, &v, trusted, sizeof trusted, 0);
    enum ts_verdict verdict = ts_verify_update(&v, &r->check);
    if (verdict == TS_NO_UPDATE) {
        return done(&j, TS_INST_NO_UPDATE, "%s", r->check.detail);
    }
    if (verdict != TS_ACCEPTED) {
        return done(&j, TS_INST_REJECTED, "%s (%s)", ts_reason_name(r->check.reason), r->check.detail);
    }
    const struct ts_target *t = &r->check.update;
    snprintf(j.img.name, sizeof j.img.name, "%s", t->name);
    j.img.version = t->version;
    j.img.length = t->length;
    memcpy(j.img.sha256, t->sha256, TS_SHA256_LEN);
    say(&j, "check", "ACCEPTED %s version %lld", j.img.name, (long long)j.img.version);
    if (j.img.version == j.st.failed_version) {
        return done(&j, TS_INST_NO_UPDATE, "version %lld was rolled back after its trial boot",
                    (long long)j.img.version);
    }
    j.slot = ts_slot_other(j.st.active);
    if (journal_save(&j, J_BEGIN) != 0) {
        return done(&j, TS_INST_ERROR, "cannot write journal");
    }
    return from_clear(&j);
}

enum ts_outcome ts_install_resume(const struct ts_install_args *a, struct ts_install_result *r)
{
    struct job j;
    int64_t step = 0;
    if (start(&j, a, r) != 0) {
        return r->outcome;
    }
    if (j.st.pending != 0) {
        say(&j, "resume", "trial boot of slot %c was interrupted", j.st.pending);
        return trial(&j);
    }
    int have = journal_load(&j, &step);
    if (have < 0) {
        return done(&j, TS_INST_ERROR, "journal unreadable");
    }
    if (have == 0) {
        return done(&j, TS_INST_IDLE, "nothing in progress");
    }
    say(&j, "resume", "journal at step %lld, slot %c", (long long)step, j.slot);
    if (j.slot == j.st.active && j.img.version == j.st.image.version) {
        return journal_drop(&j) == 0 ? done(&j, TS_INST_COMMITTED, "already switched")
                                     : done(&j, TS_INST_ERROR, "cannot remove journal");
    }
    if (j.img.version == j.st.failed_version) {
        return journal_drop(&j) == 0 ? done(&j, TS_INST_ROLLED_BACK, "already rolled back")
                                     : done(&j, TS_INST_ERROR, "cannot remove journal");
    }
    if (j.slot == j.st.active) {
        return done(&j, TS_INST_ERROR, "journal names the running slot");
    }
    char path[1024];
    if (step >= J_PLACED && ts_slot_file(path, sizeof path, a->dev, j.slot, j.img.name) == 0 &&
        ts_image_matches(path, &j.img) == 0) {
        return step == J_PLACED ? trust(&j) : pending(&j);
    }
    return from_clear(&j);
}

const char *ts_outcome_name(enum ts_outcome o)
{
    static const char *const names[] = {"COMMITTED", "ROLLED-BACK", "NO-UPDATE",
                                        "REJECTED", "IDLE", "ERROR"};
    return (unsigned)o < sizeof names / sizeof names[0] ? names[o] : "ERROR";
}

int ts_boot_load(const struct ts_conf *c, int64_t *trial_boots)
{
    return ts_conf_int(c, "trial_boots", 1, 100, trial_boots);
}
