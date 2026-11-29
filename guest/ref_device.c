#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "model.h"

static bool latest, armed, stale_reset, qualify_edge, primed;
static const char *pending;

static void power_on(void)
{
    armed = false;
    primed = false;
    pending = NULL;
}

static bool ready(void)
{
    return pending != NULL;
}

static struct reply step(enum symbol op)
{
    struct reply r = {0};
    switch (op) {
    case RESET:
        if (!stale_reset || !pending)
            power_on();
        break;
    case ARM:
        if (armed)
            r.error = EBUSY;
        armed = true;
        break;
    case EDGE_BLUE:
    case EDGE_GOLD:
        if (armed && qualify_edge && !primed) {
            primed = true;
            break;
        }
        if (armed && (!pending || latest))
            pending = op == EDGE_BLUE ? "BLUE" : "GOLD";
        break;
    case READ_SAMPLE:
        if (pending) {
            r.sample = pending;
            power_on();
        } else {
            r.error = EAGAIN;
        }
        break;
    default:
        r.error = EINVAL;
    }
    return r;
}

int main(int argc, char **argv)
{
    bool mute = false;
    int opt;
    while ((opt = getopt(argc, argv, "msr:")) != -1) {
        if (opt == 'm')
            mute = true;
        else if (opt == 's')
            stale_reset = true;  /* Fault injection: acknowledge RESET with a stale slot. */
        else if (opt == 'r' && strlen(optarg) == 1 && strchr("ABC", optarg[0])) {
            latest = optarg[0] != 'A';
            qualify_edge = optarg[0] == 'C';
        }
        else
            goto usage;
    }
    if (optind != argc)
        goto usage;
    const struct model model = { step, power_on, ready };
    return serve(&model, mute);
usage:
    fprintf(stderr, "usage: ref_device [-m] [-s] [-r A|B|C]\n");
    return 2;
}
