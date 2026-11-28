#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "bench_io.h"

static int empty_read(int fd)
{
    sample_t token;
    ssize_t n = read(fd, token, sizeof(token));
    return n == -1 && errno == EAGAIN;
}

static int acquire(const struct bench *bench, sample_t token)
{
    if (control(bench, DCMD_US_ARM) || edge(bench, "BLUE") ||
        control(bench, DCMD_US_RESET) || edge(bench, "GOLD") ||
        !empty_read(bench->reader))
        return 1;
    if (control(bench, DCMD_US_ARM) || edge(bench, "BLUE") || edge(bench, "GOLD"))
        return 1;
    if (poll_input(bench->reader, 2000) != 1 ||
        read(bench->reader, token, sizeof(sample_t)) != sizeof(sample_t))
        return 1;
    if (memcmp(token, "BLUE", 4) && memcmp(token, "GOLD", 4))
        return 1;
    return !(empty_read(bench->reader) && poll_input(bench->reader, 0) == 0);
}

int main(void)
{
    struct bench bench;
    sample_t token;
    int status = 1;
    if (open_bench(&bench) == 0) {
        status = acquire(&bench, token);
        close_bench(&bench);
    } else {
        perror(DEVICE_PATH);
    }
    if (status == 0)
        printf("sample=%.4s exit=0\n", token);
    else
        puts("acquisition failed exit=1");
    return status;
}
