/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Host-only stand-in for the QNX declarations src/qnx/ uses, written from the
 * public function reference: names and argument shapes only. It lets the host
 * gate compile the QNX layer with -fsyntax-only (make qnx-syntax) to catch our
 * own C mistakes. It is NOT a QNX header and proves nothing about the real
 * API; that is the native build on a QNX 8.0 target (make qnx).
 */
#ifndef TSQ_SHIM_H
#define TSQ_SHIM_H

#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <time.h>

#define EOK 0
#ifndef S_IFCHR
#define S_IFCHR 0020000 /* X/Open name glibc hides under strict POSIX */
#endif

/* kernel messages and pulses */
struct _pulse {
    uint16_t type, subtype;
    int8_t code;
    uint8_t zero[3];
    union sigval value;
    int32_t scoid;
};
struct _msg_info {
    pid_t pid;
    int32_t chid, scoid, coid;
};
#define _PULSE_CODE_DISCONNECT (-33)
#define _PULSE_CODE_MINAVAIL 0
#define _NTO_SIDE_CHANNEL 0x40000000
#define SIGEV_PULSE_PRIO_INHERIT (-1)
#define SIGEV_PULSE_INIT(e, c, p, k, v) ((void)(e), (void)(c), (void)(p), (void)(k), (void)(v))
int MsgReceive(int chid, void *msg, size_t bytes, struct _msg_info *info);
int MsgReply(int rcvid, long status, const void *msg, size_t bytes);
int MsgError(int rcvid, int err);
long MsgSend(int coid, const void *smsg, size_t sbytes, void *rmsg, size_t rbytes);
int MsgSendPulse(int coid, int priority, int code, int value);
int ConnectAttach(uint32_t nd, pid_t pid, int chid, unsigned index, int flags);
int ConnectDetach(int coid);

/* name_attach */
typedef struct { void *dpp; int chid; int mntid; } name_attach_t;
name_attach_t *name_attach(void *dpp, const char *path, unsigned flags);
int name_detach(name_attach_t *attach, unsigned flags);
int name_open(const char *name, int flags);
int name_close(int coid);

/* I/O messages */
#define _IO_CONNECT 0x100
#define _IO_MAX 0x1ff
#define _IO_FLAG_RD 1
#define _IO_FLAG_WR 2
#define _IO_XTYPE_MASK 0xff
#define _IO_XTYPE_NONE 0
#define _FTYPE_ANY 0
#define _DCMD_MISC 0x0500
#define __DIOT(c, n, t) ((int)(0x80000000u | (sizeof(t) << 16) | (c) | (n)))
int devctl(int fd, int dcmd, void *data, size_t n, int *info);

/* abilities */
#define PROCMGR_ADN_ROOT 0x80000000u
#define PROCMGR_ADN_NONROOT 0x40000000u
#define PROCMGR_AOP_DENY 0x20000000u
#define PROCMGR_AOP_ALLOW 0x10000000u
#define PROCMGR_AOP_LOCK 0x08000000u
#define PROCMGR_AOP_INHERIT_YES 0x04000000u
#define PROCMGR_AID_EOL 0u
#define PROCMGR_AID_PATHSPACE 1u
#define PROCMGR_AID_SETUID 2u
#define PROCMGR_AID_SPAWN_SETUID 3u
#define PROCMGR_AID_IO 4u
#define PROCMGR_AID_INTERRUPT 5u
#define PROCMGR_AID_MEM_PHYS 6u
int procmgr_ability(pid_t pid, unsigned ability, ...);

/* resource manager */
typedef struct _iofunc_attr { int mode; } iofunc_attr_t;
typedef struct _iofunc_ocb { iofunc_attr_t *attr; int ioflag; off_t offset; } iofunc_ocb_t;
#define RESMGR_HANDLE_T iofunc_attr_t
#define RESMGR_OCB_T iofunc_ocb_t
typedef struct { int rcvid; struct _msg_info info; } resmgr_context_t;
typedef struct { int dummy; } dispatch_t;
typedef resmgr_context_t dispatch_context_t;
typedef struct { unsigned flags, nparts_max, msg_max_size; } resmgr_attr_t;
typedef struct { struct { uint32_t ioflag; } connect; } io_open_t;
typedef struct { struct { uint32_t xtype; uint64_t nbytes; } i; } io_read_t;
typedef struct { struct { uint32_t xtype; uint64_t nbytes; } i; } io_write_t;
typedef struct { struct { int32_t dcmd; uint32_t nbytes; } i; struct { int32_t ret_val; } o; } io_devctl_t;
typedef struct {
    unsigned nfuncs;
    int (*open)(resmgr_context_t *, io_open_t *, RESMGR_HANDLE_T *, void *);
} resmgr_connect_funcs_t;
typedef struct {
    unsigned nfuncs;
    int (*read)(resmgr_context_t *, io_read_t *, RESMGR_OCB_T *);
    int (*write)(resmgr_context_t *, io_write_t *, RESMGR_OCB_T *);
    int (*devctl)(resmgr_context_t *, io_devctl_t *, RESMGR_OCB_T *);
} resmgr_io_funcs_t;
#define _RESMGR_CONNECT_NFUNCS 8
#define _RESMGR_IO_NFUNCS 32
#define _RESMGR_DEFAULT (-2)
#define _RESMGR_NOREPLY (-3)
#define _RESMGR_PTR(ctp, p, n) ((void)(ctp), (void)(p), (int)(n))
#define _IO_READ_GET_NBYTES(m) ((m)->i.nbytes)
#define _IO_WRITE_GET_NBYTES(m) ((m)->i.nbytes)
#define _IO_SET_WRITE_NBYTES(ctp, n) ((void)(ctp), (void)(n))
#define _DEVCTL_DATA(i) ((void *)(&(i) + 1))
void iofunc_func_init(unsigned nconnect, resmgr_connect_funcs_t *c, unsigned nio, resmgr_io_funcs_t *io);
void iofunc_attr_init(iofunc_attr_t *attr, mode_t mode, iofunc_attr_t *dattr, void *info);
int iofunc_open_default(resmgr_context_t *ctp, io_open_t *msg, iofunc_attr_t *attr, void *extra);
int iofunc_read_verify(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb, int *nonblock);
int iofunc_write_verify(resmgr_context_t *ctp, io_write_t *msg, iofunc_ocb_t *ocb, int *nonblock);
int iofunc_devctl_default(resmgr_context_t *ctp, io_devctl_t *msg, iofunc_ocb_t *ocb);
ssize_t resmgr_msgread(resmgr_context_t *ctp, void *msg, size_t bytes, size_t offset);
int resmgr_attach(dispatch_t *dpp, resmgr_attr_t *attr, const char *path, int ftype, unsigned flags,
                  const resmgr_connect_funcs_t *cf, const resmgr_io_funcs_t *iof, iofunc_attr_t *handle);
dispatch_t *dispatch_create(void);
dispatch_context_t *dispatch_context_alloc(dispatch_t *dpp);
dispatch_context_t *dispatch_block(dispatch_context_t *ctp);
int dispatch_handler(dispatch_context_t *ctp);

#endif
