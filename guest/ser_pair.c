/* Same worker protocol as pty_pair, but the reader is QNX's real serial driver
 * (devc-ser8250 on the guest's second UART). The client's controller writes go
 * to descriptor 3 = this worker's stderr; the host relay turns each A or B into
 * a byte on the UART's receive line. Rewind is an input/output flush. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

static const char *port = "/dev/ser2";

static int trial(const char *word)
{
    struct termios mode;
    int setup = open(port, O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (setup < 0 || tcgetattr(setup, &mode) < 0)
        return -1;
    cfmakeraw(&mode);
    mode.c_cflag |= CLOCAL | CREAD;
    mode.c_cc[VMIN] = 1;
    mode.c_cc[VTIME] = 0;
    if (tcsetattr(setup, TCSANOW, &mode) || tcflush(setup, TCIOFLUSH) ||
        symlink(port, "reader"))
        return -1;
    pid_t child = fork();
    if (child == 0) {
        if (dup2(2, 3) == -1 || fcntl(3, F_SETFD, 0) == -1)
            _exit(2);
        execl("./pty_client", "pty_client", "reader", word, (char *)NULL);
        _exit(2);
    }
    int status = 0;
    int ok = child > 0 && waitpid(child, &status, 0) == child &&
             WIFEXITED(status) && WEXITSTATUS(status) == 0;
    tcflush(setup, TCIOFLUSH);
    close(setup);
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
            fprintf(stderr, "serial trial failed word=%s errno=%d\n", word, errno);
            return 2;
        }
    }
    return ferror(stdin) ? 2 : 0;
}
