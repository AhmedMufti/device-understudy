/* The same executable opens the same reader alias on stock and replacement.
 * Descriptor 3 is the controller (PTY master or FIFO write end), inherited
 * from the test harness. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

static int ready(int fd, int ms)
{
    struct pollfd p = { .fd = fd, .events = POLLIN };
    int n = poll(&p, 1, ms);
    if (n < 0 || (n && (!(p.revents & POLLIN) ||
                         (p.revents & (POLLHUP | POLLERR | POLLNVAL))))) {
        fprintf(stderr, "poll result=%d revents=%x errno=%d\n", n, p.revents, errno);
        return -1;
    }
    return n;
}

/* Bytes waiting at the reader, or -1 if the service cannot say. */
static int queued(int fd)
{
    int n = 0;
    return ioctl(fd, FIONREAD, &n) < 0 ? -1 : n;  /* QNX may return the count itself */
}

static int arrived(int fd, int before)
{
    for (int i = 0; i < 400; i++) {
        if (queued(fd) > before)
            return 1;
        usleep(5000);
    }
    return 0;
}

/* A refused flush is an observation, not a harness failure. */
static const char *errname(int e)
{
    switch (e) {
    case ENOTTY: return "ENOTTY";
    case ENOSYS: return "ENOSYS";
    case EINVAL: return "EINVAL";
    case EBADF: return "EBADF";
    default: return NULL;
    }
}

int main(int argc, char **argv)
{
    if (argc != 3 || strlen(argv[2]) > 32)
        return 2;
    int flags = O_RDONLY | O_NONBLOCK | O_NOCTTY;
    int fd = open(argv[1], flags);
    int bit = ready(fd, 0);
    if (fd < 0 || bit < 0)
        return 2;
    printf("%d", bit);
    int outstanding = 0;
    for (const char *op = argv[2]; *op; ++op) {
        int rc, before;
        char data = 0;
        const char *error = "-";
        switch (*op) {
        case 'A': case 'B':
            if (outstanding >= 2) {
                fprintf(stderr, "out of scope: third outstanding byte\n");
                return 2;
            }
            before = queued(fd);
            rc = write(3, op, 1);
            if (rc != 1) { perror("controller write"); return 2; }
            /* An asynchronous line (a UART) can still be carrying the byte
             * while earlier input already makes the reader ready. */
            if (before >= 0 && !arrived(fd, before)) {
                fputs("byte did not arrive\n", stderr);
                return 2;
            }
            if (ready(fd, 2000) != 1) {
                fprintf(stderr, "reader did not become readable\n");
                return 2;
            }
            ++outstanding;
            break;
        case 'R':
            rc = read(fd, &data, 1);
            if (rc == -1 && errno == EAGAIN)
                error = "EAGAIN";
            else if (rc == 1 && (data == 'A' || data == 'B') && outstanding > 0)
                --outstanding;
            else if (rc != 0)
                return 2;
            break;
        case 'F':
            rc = tcflush(fd, TCIFLUSH);
            if (rc == 0)
                outstanding = 0;
            else if (!(error = errname(errno)))
                return 2;
            break;
        case 'O':
            if (close(fd) || (fd = open(argv[1], flags)) < 0)
                return 2;
            rc = 0;  /* successful fresh open, descriptor number is incidental */
            break;
        default:
            return 2;
        }
        bit = ready(fd, 0);
        if (bit < 0)
            return 2;
        printf(" %d,%s,%c,%d", rc, error, data ? data : '-', bit);
    }
    puts("");
    return 0;
}
