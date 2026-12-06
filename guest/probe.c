#include <errno.h>
#include <signal.h>
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/iomsg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "bench_io.h"

static int execute(const struct bench *bench, const char *op)
{
    sample_t data;
    int rc = 0;
    ssize_t n = 0;
    int read_error = 0;
    if (!strcmp(op, "READ")) {
        n = read(bench->reader, data, sizeof(data));
        if (n == -1)
            read_error = errno;
    } else if (!strcmp(op, "EDGE_BLUE") || !strcmp(op, "EDGE_GOLD")) {
        rc = edge(bench, op + 5);
    } else if (!strcmp(op, "ARM")) {
        rc = control(bench, DCMD_US_ARM);
    } else if (!strcmp(op, "RESET")) {
        rc = control(bench, DCMD_US_RESET);
    } else if (!strcmp(op, "REWIND")) {
        rc = control(bench, DCMD_US_REWIND);
    } else {
        fprintf(stderr, "unknown input symbol\n");
        return 1;
    }

    int ready = poll_input(bench->reader, 0);
    if (ready < 0) {
        perror("poll");
        return 1;
    }
    if (rc && !(rc == EBUSY && !strcmp(op, "ARM"))) {
        fprintf(stderr, "%s devctl returned %d\n", op, rc);
        return 1;
    }
    if (!strcmp(op, "REWIND")) {
        printf("INITIAL %d\n", ready);
    } else if (!strcmp(op, "READ")) {
        if (n == -1 && read_error == EAGAIN)
            printf("-1 EAGAIN - %d\n", ready);
        else if (n == sizeof(data)) {
            printf("4 - ");
            for (size_t i = 0; i < sizeof(data); ++i)
                printf("%02x", (unsigned)(unsigned char)data[i]);
            printf(" %d\n", ready);
        } else {
            fprintf(stderr, "unexpected read count %zd errno %d\n", n, read_error);
            return 1;
        }
    } else {
        printf("%s - - %d\n", rc ? "EBUSY" : "0", ready);
    }
    return fflush(stdout) == EOF;
}

/* Use a separate process for each trial. Block SIGUSR1 so its pending bit is
 * observable after the synchronous edge and readiness snapshot, without a timer. */
static int registered_edge(const struct bench *bench)
{
    sigset_t mask, pending;
    struct sigevent event;
    sigemptyset(&mask);
    sigaddset(&mask, SIGUSR1);
    if (sigprocmask(SIG_BLOCK, &mask, NULL) ||
        control(bench, DCMD_US_REWIND) || control(bench, DCMD_US_ARM))
        return 1;
    SIGEV_SIGNAL_INIT(&event, SIGUSR1);
    if (MsgRegisterEvent(&event, bench->reader) < 0 ||
        ionotify(bench->reader, _NOTIFY_ACTION_POLLARM, _NOTIFY_COND_INPUT, &event) != 0 ||
        sigpending(&pending) || sigismember(&pending, SIGUSR1) != 0) {
        perror("register notification");
        return 1;
    }
    if (edge(bench, "BLUE"))
        return 1;
    int bit = poll_input(bench->reader, 0);
    if (bit < 0 || sigpending(&pending))
        return 1;
    printf("registered=1 POLLIN=%d signal-pending=%d\n", bit, sigismember(&pending, SIGUSR1));
    return 0;
}

int main(int argc, char **argv)
{
    struct bench bench;
    int mode = 0, opt = 1;
    if (opt < argc && !strcmp(argv[opt], "--wait")) { mode = 1; ++opt; }
    if (opt < argc && !strcmp(argv[opt], "--notify")) { mode = 2; ++opt; }
    const char *path = opt < argc ? argv[opt++] : DEVICE_PATH;
    if (opt != argc || path[0] != '/') {
        fprintf(stderr, "usage: probe [--wait|--notify] [/dev/path]\n");
        return 2;
    }
    if (open_bench_path(&bench, path) < 0) {
        perror(path);
        return 1;
    }
    int status = 0;
    if (mode == 2) {
        status = registered_edge(&bench);
    } else if (mode == 1) {
        int ready = poll_input(bench.reader, 5000);
        if (ready < 0) {
            perror("poll");
            status = 1;
        } else {
            puts(ready ? "POLLIN" : "TIMEOUT");
        }
    } else {
        char line[32];
        while (fgets(line, sizeof(line), stdin)) {
            char *end = strchr(line, '\n');
            if (!end) {
                fprintf(stderr, "invalid input framing\n");
                status = 1;
                break;
            }
            *end = '\0';
            if (execute(&bench, line)) {
                status = 1;
                break;
            }
        }
        if (ferror(stdin))
            status = 1;
    }
    close_bench(&bench);
    return status;
}
