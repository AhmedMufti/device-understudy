#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/stat.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "device.h"
#include "model.h"

/* One path, one dispatch thread. No state belongs to an individual open. */
static const struct model *device;
static bool muted;
static iofunc_notify_t watchers[3];

static void check_transition(bool was_ready)
{
    if (!muted && !was_ready && device->ready())
        iofunc_notify_trigger(watchers, 1, IOFUNC_NOTIFY_INPUT);
}

static int on_notify(resmgr_context_t *ctp, io_notify_t *msg, iofunc_ocb_t *ocb)
{
    (void)ocb;
    int conditions = device->ready() ? _NOTIFY_COND_INPUT : 0;
    int armed = 0;
    int status = iofunc_notify(ctp, msg, watchers, conditions, NULL, &armed);
    if (armed)
        fprintf(stderr, "notify armed pid=%ld\n", (long)ctp->info.pid);
    return status;
}

static int on_close_dup(resmgr_context_t *ctp, io_close_t *msg, iofunc_ocb_t *ocb)
{
    iofunc_notify_trigger_strict(ctp, watchers, INT_MAX, IOFUNC_NOTIFY_INPUT);
    iofunc_notify_trigger_strict(ctp, watchers, INT_MAX, IOFUNC_NOTIFY_OUTPUT);
    iofunc_notify_trigger_strict(ctp, watchers, INT_MAX, IOFUNC_NOTIFY_OBAND);
    iofunc_notify_remove(ctp, watchers);
    return iofunc_close_dup_default(ctp, msg, ocb);
}

static int on_read(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb)
{
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;
    size_t size = _IO_READ_GET_NBYTES(msg);
    if (size == 0) {
        _IO_SET_READ_NBYTES(ctp, 0);
        return EOK;
    }
    if (size != sizeof(sample_t))
        return EINVAL;

    bool was_ready = device->ready();
    struct reply r = device->step(READ_SAMPLE);
    check_transition(was_ready);
    if (r.error)
        return r.error;
    _IO_SET_READ_NBYTES(ctp, sizeof(sample_t));
    memcpy(msg, r.sample, sizeof(sample_t));
    return _RESMGR_PTR(ctp, msg, sizeof(sample_t));
}

static int on_devctl(resmgr_context_t *ctp, io_devctl_t *msg, iofunc_ocb_t *ocb)
{
    enum symbol op = ARM;
    int cmd = msg->i.dcmd;
    if (cmd == DCMD_US_EDGE) {
        sample_t token;
        if (!(ocb->ioflag & _IO_FLAG_WR))
            return EBADF;
        if (msg->i.nbytes != sizeof(token))
            return EINVAL;
        ssize_t n = resmgr_msgget(ctp, token, sizeof(token), sizeof(msg->i));
        if (n == -1)
            return errno;
        if (n != sizeof(token))
            return EBADMSG;
        if (!memcmp(token, "BLUE", sizeof(token)))
            op = EDGE_BLUE;
        else if (!memcmp(token, "GOLD", sizeof(token)))
            op = EDGE_GOLD;
        else
            return EINVAL;
    } else if (cmd == DCMD_US_ARM || cmd == DCMD_US_RESET || cmd == DCMD_US_REWIND) {
        if (msg->i.nbytes != 0)
            return EINVAL;
        if (!(ocb->ioflag & (_IO_FLAG_RD | _IO_FLAG_WR)))
            return EBADF;
        op = cmd == DCMD_US_RESET ? RESET : ARM;
    } else {
        return iofunc_devctl_default(ctp, msg, ocb);
    }

    bool was_ready = device->ready();
    int error = EOK;
    if (cmd == DCMD_US_REWIND)
        device->rewind();
    else
        error = device->step(op).error;
    check_transition(was_ready);
    if (error)
        return error;
    memset(&msg->o, 0, sizeof(msg->o));
    return _RESMGR_PTR(ctp, &msg->o, sizeof(msg->o));
}

int serve(const struct model *model, bool mute)
{
    resmgr_connect_funcs_t connect;
    resmgr_io_funcs_t io;
    iofunc_attr_t attr;
    device = model;
    muted = mute;
    device->rewind();

    dispatch_t *dispatch = dispatch_create();
    if (!dispatch) {
        perror("dispatch_create");
        return EXIT_FAILURE;
    }
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect, _RESMGR_IO_NFUNCS, &io);
    io.read = on_read;
    io.devctl = on_devctl;
    io.notify = on_notify;
    io.close_dup = on_close_dup;
    iofunc_attr_init(&attr, S_IFCHR | 0666, NULL, NULL);
    IOFUNC_NOTIFY_INIT(watchers);
    if (resmgr_attach(dispatch, NULL, DEVICE_PATH, _FTYPE_ANY, 0, &connect, &io, &attr) == -1) {
        perror("resmgr_attach " DEVICE_PATH);
        return EXIT_FAILURE;
    }
    dispatch_context_t *ctx = dispatch_context_alloc(dispatch);
    if (!ctx) {
        perror("dispatch_context_alloc");
        return EXIT_FAILURE;
    }
    for (;;) {
        dispatch_context_t *next = dispatch_block(ctx);
        if (!next) {
            if (errno == EINTR)
                continue;
            perror("dispatch_block");
            return EXIT_FAILURE;
        }
        ctx = next;
        dispatch_handler(ctx);
    }
}
