/* Native routing only. Each accepted call takes one observed table edge. */
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/dcmd_chr.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>

#define MAX_STATES 16
static const char ops[] = "ABRFO";
struct cell { int dest, count, error, ready; char data; };
static struct cell rows[MAX_STATES][5];
static int state, readable;
static iofunc_notify_t watchers[3];

static int load(FILE *f)
{
    int n;
    char line[80], extra;
    if (!fgets(line, sizeof(line), f) || sscanf(line, "PTY1 %d %c", &n, &extra) != 1 ||
        n < 1 || n > MAX_STATES)
        return -1;
    int bits[MAX_STATES];
    for (int i = 0; i < n; i++) bits[i] = i ? -1 : 0;
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < 5; j++) {
            int src, offset;
            char op, err[8];
            if (!fgets(line, sizeof(line), f) ||
                sscanf(line, "%d %c %n", &src, &op, &offset) != 2 || src != i || op != ops[j])
                return -1;
            struct cell *c = &rows[i][j];
            if (j < 2 && !strcmp(line + offset, "-\n")) {
                c->dest = -1;
                continue;
            }
            if (sscanf(line + offset, "%d %d,%7[^,],%c,%d %c",
                       &c->dest, &c->count, err, &c->data, &c->ready, &extra) != 5 ||
                c->dest < 0 || c->dest >= n || (c->ready != 0 && c->ready != 1))
                return -1;
            c->error = !strcmp(err, "EAGAIN") ? EAGAIN : !strcmp(err, "ENOTTY") ? ENOTTY : 0;
            if ((!c->error && strcmp(err, "-")) ||
                (c->error == EAGAIN && !(op == 'R' && c->count == -1 && c->data == '-')) ||
                (c->error == ENOTTY && !(op == 'F' && c->count == -1 && c->data == '-')))
                return -1;
            if (!c->error) {
                if (op == 'R') {
                    if (!(c->count == 0 && c->data == '-') &&
                        !(c->count == 1 && (c->data == 'A' || c->data == 'B')))
                        return -1;
                } else if (c->count != (j < 2 ? 1 : 0) || c->data != '-') {
                    return -1;
                }
            }
            if (bits[c->dest] >= 0 && c->ready != bits[c->dest])
                return -1;
            bits[c->dest] = c->ready;
        }
    }
    return fgetc(f) == EOF && !ferror(f) ? 0 : -1;
}

static struct cell *step(char op)
{
    struct cell *c = &rows[state][strchr(ops, op) - ops];
    if (c->dest >= 0) {
        state = c->dest;
        readable = c->ready;
    }
    return c;
}

static int on_open(resmgr_context_t *ctp, io_open_t *msg, iofunc_attr_t *attr, void *extra)
{
    int rc = iofunc_open_default(ctp, msg, attr, extra);
    if (!rc && (msg->connect.ioflag & _IO_FLAG_RD))
        step('O');
    return rc;
}

static int on_read(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb)
{
    int rc = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (rc) return rc;
    if (_IO_READ_GET_NBYTES(msg) != 1 || msg->i.xtype != _IO_XTYPE_NONE)
        return EINVAL;
    struct cell *c = step('R');
    if (c->error) return c->error;
    _IO_SET_READ_NBYTES(ctp, c->count);
    return c->count ? _RESMGR_PTR(ctp, &c->data, 1) : EOK;
}

static int on_write(resmgr_context_t *ctp, io_write_t *msg, iofunc_ocb_t *ocb)
{
    char byte;
    int rc = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (rc) return rc;
    if (_IO_WRITE_GET_NBYTES(msg) != 1 || msg->i.xtype != _IO_XTYPE_NONE ||
        resmgr_msgget(ctp, &byte, 1, sizeof(msg->i)) != 1 || (byte != 'A' && byte != 'B'))
        return EINVAL;
    struct cell *c = step(byte);
    if (c->dest < 0) return EOVERFLOW;
    _IO_SET_WRITE_NBYTES(ctp, c->count);
    return EOK;
}

static int on_devctl(resmgr_context_t *ctp, io_devctl_t *msg, iofunc_ocb_t *ocb)
{
    if (msg->i.dcmd != DCMD_CHR_TCFLUSH)
        return iofunc_devctl_default(ctp, msg, ocb);
    int flags = -1;
    if (msg->i.nbytes != sizeof(flags) ||
        resmgr_msgget(ctp, &flags, sizeof(flags), sizeof(msg->i)) != sizeof(flags) ||
        flags != TCIFLUSH) {
        fprintf(stderr, "unsupported TCFLUSH size=%u flags=%d\n", msg->i.nbytes, flags);
        return EINVAL;
    }
    struct cell *c = step('F');
    if (c->error) return c->error;
    memset(&msg->o, 0, sizeof(msg->o));
    return _RESMGR_PTR(ctp, &msg->o, sizeof(msg->o));
}

static int on_notify(resmgr_context_t *ctp, io_notify_t *msg, iofunc_ocb_t *ocb)
{
    (void)ocb;
    return iofunc_notify(ctp, msg, watchers, readable ? _NOTIFY_COND_INPUT : 0, NULL, NULL);
}

static int on_close(resmgr_context_t *ctp, io_close_t *msg, iofunc_ocb_t *ocb)
{
    iofunc_notify_remove(ctp, watchers);
    return iofunc_close_dup_default(ctp, msg, ocb);
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    FILE *f = fopen(argv[1], "r");
    if (!f || load(f) || fclose(f)) { fprintf(stderr, "invalid PTY table\n"); return 2; }
    dispatch_t *d = dispatch_create();
    if (!d) return 2;
    resmgr_connect_funcs_t con;
    resmgr_io_funcs_t io;
    iofunc_attr_t attr;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &con, _RESMGR_IO_NFUNCS, &io);
    con.open = on_open;
    io.read = on_read;
    io.write = on_write;
    io.devctl = on_devctl;
    io.notify = on_notify;
    io.close_dup = on_close;
    iofunc_attr_init(&attr, S_IFCHR | 0600, NULL, NULL);
    IOFUNC_NOTIFY_INIT(watchers);
    if (resmgr_attach(d, NULL, argv[2], _FTYPE_ANY, 0, &con, &io, &attr) < 0) {
        perror("resmgr_attach"); return 2;
    }
    dispatch_context_t *ctx = dispatch_context_alloc(d);
    while (ctx && (ctx = dispatch_block(ctx))) dispatch_handler(ctx);
    return 2;
}
