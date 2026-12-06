/* Run in an isolated deployment directory. Each word owns one fresh pair. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>
#include <unix.h>

static int trial(const char *word)
{
    int master, setup;
    char slave[256];
    struct termios mode;
    if (openpty(&master, &setup, slave, NULL, NULL) < 0 ||
        tcgetattr(setup, &mode) < 0)
        return -1;
    cfmakeraw(&mode);
    mode.c_cc[VMIN] = 1;
    mode.c_cc[VTIME] = 0;
    if (tcsetattr(setup, TCSANOW, &mode) || symlink(slave, "reader"))
        return -1;
    pid_t child = fork();
    if (child == 0) {
        if (dup2(master, 3) == -1 || fcntl(3, F_SETFD, 0) == -1)
            _exit(2);
        execl("./pty_client", "pty_client", "reader", word, (char *)NULL);
        _exit(2);
    }
    int status = 0;
    int ok = child > 0 && waitpid(child, &status, 0) == child &&
             WIFEXITED(status) && WEXITSTATUS(status) == 0;
    close(setup);
    close(master);
    if (unlink("reader") || !ok)
        return -1;
    return 0;
}

int main(void)
{
    char word[35];
    while (fgets(word, sizeof(word), stdin)) {
        char *end = strchr(word, '\n');
        if (!end)
            return 2;
        *end = 0;
        if (trial(word)) {
            fprintf(stderr, "stock trial failed word=%s errno=%d\n", word, errno);
            return 2;
        }
    }
    return ferror(stdin) ? 2 : 0;
}
