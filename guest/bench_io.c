#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <string.h>
#include <unistd.h>
#include "bench_io.h"

int open_bench(struct bench *bench)
{
    return open_bench_path(bench, DEVICE_PATH);
}

int open_bench_path(struct bench *bench, const char *path)
{
    bench->reader = open(path, O_RDONLY | O_NONBLOCK);
    if (bench->reader == -1)
        return -1;
    bench->stimulus = open(path, O_WRONLY);
    if (bench->stimulus == -1) {
        int error = errno;
        close(bench->reader);
        errno = error;
        return -1;
    }
    return 0;
}

void close_bench(const struct bench *bench)
{
    close(bench->stimulus);
    close(bench->reader);
}

int control(const struct bench *bench, int command)
{
    return devctl(bench->reader, command, NULL, 0, NULL);
}

int edge(const struct bench *bench, const char token[4])
{
    sample_t data;
    memcpy(data, token, sizeof(data));
    return devctl(bench->stimulus, DCMD_US_EDGE, data, sizeof(data), NULL);
}

int poll_input(int fd, int timeout_ms)
{
    struct pollfd pfd = { .fd = fd, .events = POLLIN };
    int count = poll(&pfd, 1, timeout_ms);
    if (count <= 0)
        return count;
    if (count == 1 && (pfd.revents & POLLIN) &&
        !(pfd.revents & (POLLERR | POLLHUP | POLLNVAL)))
        return 1;
    errno = EIO;
    return -1;
}
