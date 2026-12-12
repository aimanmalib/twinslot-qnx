/* SPDX-License-Identifier: Apache-2.0 */
/*
 * What the four QNX processes share (docs/decisions/0005):
 *
 *   ts-launch       supervisor; started with sudo, locks its abilities and
 *                   drops to the calling user before it starts anything
 *     ts-slotd      resource manager: /dev/twinslot/{status,active,pending}
 *     ts-agent      the installer (src/core/install.c); asks ts-launch for
 *                   every trial boot and announces slot changes to ts-slotd
 *     ts-vehicle-app  the demo application image in the active slot; sends
 *                   heartbeat pulses to ts-launch
 *
 * Every decision is made by src/core/: install and roll back (install.c),
 * the trial verdict (trial.c), image behaviour (trial.c). This layer only
 * moves messages, pulses and processes.
 */
#ifndef TWINSLOT_TSQ_H
#define TWINSLOT_TSQ_H

#include <stdint.h>
#include <sys/types.h>

#include <devctl.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>

/* Protocol names: part of the interface, like a device node. */
#define TSQ_LAUNCH_NAME "twinslot-launch"
#define TSQ_DEV_DIR "/dev/twinslot"
#define TSQ_DEV_STATUS TSQ_DEV_DIR "/status"
#define TSQ_DEV_ACTIVE TSQ_DEV_DIR "/active"
#define TSQ_DEV_PENDING TSQ_DEV_DIR "/pending"

/* Pulses to ts-launch; value.sival_int carries the sender's pid. */
#define TSQ_PULSE_TICK (_PULSE_CODE_MINAVAIL + 1)
#define TSQ_PULSE_BEAT (_PULSE_CODE_MINAVAIL + 2)
#define TSQ_PULSE_FAULT (_PULSE_CODE_MINAVAIL + 3)

/* Message ts-agent -> ts-launch: "boot this image on trial". Types start
 * above the I/O range a name_attach channel also receives. */
#define TSQ_MSG_TRIAL (_IO_MAX + 1)

struct tsq_trial_msg {
    uint16_t type; /* TSQ_MSG_TRIAL */
    uint16_t zero;
    char path[512]; /* image file in the slot on trial */
};

struct tsq_trial_reply {
    int32_t healthy; /* 1 healthy, 0 failed */
    int32_t beats, ticks;
    char why[80];
};

/* devctl on ts-slotd: only its parent (ts-launch) may name the one pid that
 * may open active and pending for writing. */
#define DCMD_TSQ_SET_WRITER __DIOT(_DCMD_MISC, 0x71, int32_t)

/* Started by root through sudo: keep PATHSPACE for the calling user (needed
 * by resmgr_attach and name_attach), deny the abilities nothing here needs,
 * lock all of it for every child, then switch to SUDO_UID/SUDO_GID.
 * Not root: does nothing (the children keep the caller's abilities).
 * Returns 0 or -1 with a message on stderr. */
int tsq_lock_and_drop(const char *who);

/* posix_spawn path with argv; returns the pid or -1. */
pid_t tsq_spawn(const char *path, char *const argv[]);

/* JSON line {"event":<event>,"role":<role>,<extra>} on stdout, flushed. */
void tsq_event(const char *event, const char *role, const char *fmt, ...)
    __attribute__((format(printf, 3, 4)));

/* Write text to one of the ts-slotd files. Returns 0, or -1 with errno. */
int tsq_dev_write(const char *path, const char *text);

#endif
