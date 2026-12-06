#ifndef UNDERSTUDY_BENCH_IO_H
#define UNDERSTUDY_BENCH_IO_H

#include "device.h"

struct bench {
    int reader;
    int stimulus;
};

int open_bench(struct bench *bench);
int open_bench_path(struct bench *bench, const char *path);
void close_bench(const struct bench *bench);
/* devctl returns its error number directly. */
int control(const struct bench *bench, int command);
int edge(const struct bench *bench, const char token[4]);
/* Returns 0 on timeout, 1 for POLLIN, or -1 with errno set. */
int poll_input(int fd, int timeout_ms);

#endif
