/* SPDX-License-Identifier: Apache-2.0 */
/*
 * ts-slotd: resource manager for the slot state of one device folder.
 *
 *   ts-slotd --dev DIR
 *
 *   /dev/twinslot/status   read: the whole state (src/core/slots.c)
 *   /dev/twinslot/active   read: "<slot> <name> <version>"; write: see below
 *   /dev/twinslot/pending  read: "<slot> <version>" or "none"; write: see below
 *
 * The state file on disk stays the single durable switch (written only by
 * src/core/install.c, crash-safe). ts-slotd is the one interface the other
 * processes get, and it guards who may announce a change:
 *   - io_open refuses a write open of active or pending with EACCES unless
 *     the client is the writer pid that ts-launch (our parent, checked) named
 *     through devctl DCMD_TSQ_SET_WRITER;
 *   - io_write does not take the writer's word: it re-reads the state file
 *     and answers EINVAL when the announced slot is not what the file says.
 */
#if defined(__QNX__)

#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/stat.h>
#include <unistd.h>

#include "tsq.h"
#include "twinslot/slots.h"

enum { F_STATUS, F_ACTIVE, F_PENDING, F_COUNT };
static const char *const PATHS[F_COUNT] = {TSQ_DEV_STATUS, TSQ_DEV_ACTIVE, TSQ_DEV_PENDING};
static const char *const NAMES[F_COUNT] = {"status", "active", "pending"};

static struct {
    const char *dev;
    iofunc_attr_t attr[F_COUNT];
    pid_t writer;
    struct ts_state st;
    int have_state;
    char err[200];
} S;

static int which(const iofunc_attr_t *attr)
{
    for (int f = 0; f < F_COUNT; f++) {
        if (attr == &S.attr[f]) {
            return f;
        }
    }
    return F_STATUS;
}

static void reload(void)
{
    S.have_state = ts_state_load(S.dev, &S.st, S.err, sizeof S.err) == 0;
}

static size_t render(int f, char *out, size_t cap)
{
    reload();
    if (!S.have_state) {
        return (size_t)snprintf(out, cap, "unreadable: %s\n", S.err);
    }
    const struct ts_state *st = &S.st;
    int n;
    if (f == F_ACTIVE) {
        n = snprintf(out, cap, "%c %s %lld\n", st->active, st->image.name, (long long)st->image.version);
    } else if (f == F_PENDING) {
        n = st->pending ? snprintf(out, cap, "%c %lld\n", st->pending, (long long)st->trial.version)
                        : snprintf(out, cap, "none\n");
    } else {
        n = snprintf(out, cap, "active = %c\nversion = %lld\npending = %c\ntrial_boots = %lld\n"
                               "failed_version = %lld\n", st->active, (long long)st->image.version,
                     st->pending ? st->pending : '-', (long long)st->trial_boots,
                     (long long)st->failed_version);
    }
    return n < 0 ? 0 : (size_t)n >= cap ? cap - 1 : (size_t)n;
}

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra)
{
    int f = which(handle);
    if ((msg->connect.ioflag & _IO_FLAG_WR) != 0 && f != F_STATUS && ctp->info.pid != S.writer) {
        tsq_event("refused", "ts-slotd", "\"file\":\"%s\",\"pid\":%d,\"errno\":\"EACCES\"", NAMES[f],
                  (int)ctp->info.pid);
        return EACCES;
    }
    if ((msg->connect.ioflag & _IO_FLAG_WR) != 0 && f == F_STATUS) {
        return EACCES;
    }
    return iofunc_open_default(ctp, msg, handle, extra);
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    static char text[512];
    int st = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (st != EOK) {
        return st;
    }
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) {
        return ENOSYS;
    }
    size_t n = render(which(ocb->attr), text, sizeof text);
    size_t off = ocb->offset < 0 ? n : (size_t)ocb->offset;
    size_t k = off < n ? n - off : 0;
    if (k > (size_t)_IO_READ_GET_NBYTES(msg)) {
        k = (size_t)_IO_READ_GET_NBYTES(msg);
    }
    ocb->offset += (off_t)k;
    MsgReply(ctp->rcvid, (long)k, text + (k ? off : 0), k);
    return _RESMGR_NOREPLY;
}

static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb)
{
    char buf[32];
    int st = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (st != EOK) {
        return st;
    }
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) {
        return ENOSYS;
    }
    size_t n = (size_t)_IO_WRITE_GET_NBYTES(msg);
    if (n == 0 || n >= sizeof buf) {
        return EINVAL;
    }
    if (resmgr_msgread(ctp, buf, n, sizeof msg->i) != (ssize_t)n) {
        return EIO;
    }
    buf[n] = '\0';
    buf[strcspn(buf, "\n")] = '\0';
    reload();
    int f = which(ocb->attr);
    int match = S.have_state &&
                (f == F_ACTIVE ? buf[0] == S.st.active && buf[1] == '\0'
                               : strcmp(buf, "none") == 0 ? S.st.pending == 0
                                                          : buf[0] == S.st.pending && buf[1] == '\0');
    tsq_event("announce", "ts-slotd", "\"file\":\"%s\",\"value\":\"%s\",\"matches_state\":%s", NAMES[f],
              buf, match ? "true" : "false");
    if (!match) {
        return EINVAL;
    }
    _IO_SET_WRITE_NBYTES(ctp, n);
    return EOK;
}

static int io_devctl(resmgr_context_t *ctp, io_devctl_t *msg, RESMGR_OCB_T *ocb)
{
    int st = iofunc_devctl_default(ctp, msg, ocb);
    if (st != _RESMGR_DEFAULT) {
        return st;
    }
    if (msg->i.dcmd != DCMD_TSQ_SET_WRITER) {
        return ENOSYS;
    }
    if (ctp->info.pid != getppid()) {
        return EPERM;
    }
    int32_t pid;
    memcpy(&pid, _DEVCTL_DATA(msg->i), sizeof pid);
    S.writer = (pid_t)pid;
    tsq_event("writer", "ts-slotd", "\"pid\":%d", (int)pid);
    memset(&msg->o, 0, sizeof msg->o);
    return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o);
}

int main(int argc, char **argv)
{
    static resmgr_connect_funcs_t cf;
    static resmgr_io_funcs_t iof;
    resmgr_attr_t rattr;
    if (argc != 3 || strcmp(argv[1], "--dev") != 0) {
        fprintf(stderr, "usage: ts-slotd --dev DIR\n");
        return 2;
    }
    S.dev = argv[2];
    S.writer = -1;
    dispatch_t *dpp = dispatch_create();
    if (dpp == NULL) {
        fprintf(stderr, "ts-slotd: dispatch_create: %s\n", strerror(errno));
        return 2;
    }
    memset(&rattr, 0, sizeof rattr);
    rattr.nparts_max = 1;
    rattr.msg_max_size = sizeof(io_devctl_t) + sizeof(int32_t);
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cf, _RESMGR_IO_NFUNCS, &iof);
    cf.open = io_open;
    iof.read = io_read;
    iof.write = io_write;
    iof.devctl = io_devctl;
    for (int f = 0; f < F_COUNT; f++) {
        iofunc_attr_init(&S.attr[f], S_IFCHR | 0666, NULL, NULL);
        if (resmgr_attach(dpp, &rattr, PATHS[f], _FTYPE_ANY, 0, &cf, &iof, &S.attr[f]) == -1) {
            fprintf(stderr, "ts-slotd: resmgr_attach %s: %s\n", PATHS[f], strerror(errno));
            return 2;
        }
    }
    reload();
    tsq_event("ready", "ts-slotd", "\"pid\":%d,\"state\":%s", (int)getpid(), S.have_state ? "true" : "false");
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    for (;;) {
        if ((ctp = dispatch_block(ctp)) == NULL) {
            fprintf(stderr, "ts-slotd: dispatch_block: %s\n", strerror(errno));
            return 2;
        }
        dispatch_handler(ctp);
    }
}

#else
#include <stdio.h>
int main(void)
{
    fprintf(stderr, "ts-slotd runs on QNX 8.0 only (make qnx on the target)\n");
    return 2;
}
#endif /* __QNX__ */
