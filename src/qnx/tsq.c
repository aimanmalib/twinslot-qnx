/* SPDX-License-Identifier: Apache-2.0 */
/* Helpers shared by the QNX processes; see tsq.h. */
#if defined(__QNX__)

#include "tsq.h"

#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/procmgr.h>
#include <unistd.h>

extern char **environ;

int tsq_lock_and_drop(const char *who)
{
    if (geteuid() != 0) {
        fprintf(stderr, "%s: not started as root; abilities unchanged\n", who);
        return 0;
    }
    const char *su = getenv("SUDO_UID"), *sg = getenv("SUDO_GID");
    long uid = su != NULL ? strtol(su, NULL, 10) : 0;
    long gid = sg != NULL ? strtol(sg, NULL, 10) : 0;
    if (uid <= 0 || gid <= 0) {
        fprintf(stderr, "%s: start me with sudo from a normal user; nothing here runs as root\n", who);
        return -1;
    }
    /* Nonroot domain: what the processes keep after the uid switch, the same
     * for every child (INHERIT_YES) and fixed for good (LOCK). */
    const unsigned dom = PROCMGR_ADN_NONROOT | PROCMGR_AOP_INHERIT_YES | PROCMGR_AOP_LOCK;
    int st = procmgr_ability(0, dom | PROCMGR_AOP_ALLOW | PROCMGR_AID_PATHSPACE,
                             dom | PROCMGR_AOP_DENY | PROCMGR_AID_SETUID,
                             dom | PROCMGR_AOP_DENY | PROCMGR_AID_SPAWN_SETUID,
                             dom | PROCMGR_AOP_DENY | PROCMGR_AID_IO,
                             dom | PROCMGR_AOP_DENY | PROCMGR_AID_INTERRUPT,
                             dom | PROCMGR_AOP_DENY | PROCMGR_AID_MEM_PHYS, PROCMGR_AID_EOL);
    if (st != EOK) {
        fprintf(stderr, "%s: procmgr_ability: %s\n", who, strerror(st));
        return -1;
    }
    if (setgid((gid_t)gid) != 0 || setuid((uid_t)uid) != 0) {
        fprintf(stderr, "%s: switching to uid %ld: %s\n", who, uid, strerror(errno));
        return -1;
    }
    /* The pid lets the run script stop this process: it no longer runs as root. */
    tsq_event("abilities", who, "\"pid\":%d,\"uid\":%ld,\"kept\":\"pathspace\",\"locked\":true", (int)getpid(), uid);
    return 0;
}

pid_t tsq_spawn(const char *path, char *const argv[])
{
    pid_t pid;
    int st = posix_spawn(&pid, path, NULL, NULL, argv, environ);
    if (st != 0) {
        fprintf(stderr, "ts-launch: posix_spawn %s: %s\n", path, strerror(st));
        return -1;
    }
    return pid;
}

void tsq_event(const char *event, const char *role, const char *fmt, ...)
{
    char extra[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(extra, sizeof extra, fmt, ap);
    va_end(ap);
    printf("{\"event\":\"%s\",\"role\":\"%s\"%s%s}\n", event, role, extra[0] ? "," : "", extra);
    fflush(stdout);
}

int tsq_dev_write(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY);
    if (fd < 0) {
        return -1;
    }
    size_t n = strlen(text);
    ssize_t w = write(fd, text, n);
    int saved = errno;
    close(fd);
    errno = saved;
    return w == (ssize_t)n ? 0 : -1;
}

#else
typedef int tsq_host_stub; /* QNX only; ISO C forbids an empty unit */
#endif /* __QNX__ */
