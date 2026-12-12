/* Hand-written stand-in: the same worker protocol as pty_pair, but each word
 * owns a fresh FIFO served by the stock QNX pipe manager instead of a PTY. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static int trial(const char *word)
{
    if (mkfifo("reader", 0600))
        return -1;
    /* Like the PTY setup slave, a holder keeps the read side alive so the
     * controller can open and the client may close and reopen its reader. */
    int holder = open("reader", O_RDONLY | O_NONBLOCK);
    int writer = holder < 0 ? -1 : open("reader", O_WRONLY | O_NONBLOCK);
    if (writer < 0)
        return -1;
    pid_t child = fork();
    if (child == 0) {
        if (dup2(writer, 3) == -1 || fcntl(3, F_SETFD, 0) == -1)
            _exit(2);
        execl("./pty_client", "pty_client", "reader", word, (char *)NULL);
        _exit(2);
    }
    int status = 0;
    int ok = child > 0 && waitpid(child, &status, 0) == child &&
             WIFEXITED(status) && WEXITSTATUS(status) == 0;
    close(writer);
    close(holder);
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
            fprintf(stderr, "fifo trial failed word=%s errno=%d\n", word, errno);
            return 2;
        }
    }
    return ferror(stdin) ? 2 : 0;
}
