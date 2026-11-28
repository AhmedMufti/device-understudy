#include <errno.h>
#include <openssl/evp.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "model.h"

enum { MAX_STATES = 8, MAX_BYTES = 8192, DIGEST_SIZE = 32 };
static const char *const names[SYMBOL_COUNT] = {
    "ARM", "RESET", "EDGE_BLUE", "EDGE_GOLD", "READ"
};
struct cell {
    unsigned target;
    struct reply reply;
};
static struct cell rows[MAX_STATES][SYMBOL_COUNT];
static bool pollin[MAX_STATES];
static unsigned state;

static bool valid_hash(const char *payload, size_t size, const char *trailer, const char *pin)
{
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned len = 0;
    char hex[2 * DIGEST_SIZE + 1];
    if (EVP_Digest(payload, size, digest, &len, EVP_sha256(), NULL) != 1 || len != DIGEST_SIZE)
        return false;
    for (unsigned i = 0; i < len; ++i)
        snprintf(hex + 2*i, 3, "%02x", (unsigned)digest[i]);
    return !strncmp(trailer, "SHA256 ", 7) && !memcmp(trailer + 7, hex, 64)
        && trailer[71] == '\n' && (!pin || !strcmp(pin, hex));
}

/* Every record must have its terminating LF, including the last cell. */
static char *take_line(char **cursor)
{
    char *line = *cursor;
    char *end = strchr(line, '\n');
    if (!end)
        return NULL;
    *end = '\0';
    *cursor = end + 1;
    return line;
}

static bool parse_cell(char *line, unsigned src, enum symbol op, unsigned count)
{
    char prefix[24];
    int len = snprintf(prefix, sizeof(prefix), "%u %s ", src, names[op]);
    if (!line || strncmp(line, prefix, len))
        return false;
    char *p = line + len;
    if (p[0] < '0' || p[0] >= (int)('0' + count) || p[1] != ' ')
        return false;
    struct cell *c = &rows[src][op];
    c->target = (unsigned)(p[0] - '0');
    p += 2;

    char *bit = strrchr(p, ' ');
    if (!bit || bit[1] != (pollin[c->target] ? '1' : '0') || bit[2] != '\0')
        return false;
    *bit = '\0';

    if (op == READ_SAMPLE) {
        if (!strcmp(p, "4 - 424c5545"))
            c->reply.sample = "BLUE";
        else if (!strcmp(p, "4 - 474f4c44"))
            c->reply.sample = "GOLD";
        else if (!strcmp(p, "-1 EAGAIN -"))
            c->reply.error = EAGAIN;
        else
            return false;
    } else if (op == ARM && !strcmp(p, "EBUSY - -")) {
        c->reply.error = EBUSY;
    } else if (strcmp(p, "0 - -")) {
        return false;
    }
    return true;
}

static bool load_table(FILE *file, const char *pin)
{
    char blob[MAX_BYTES + 1];
    size_t size = fread(blob, 1, sizeof(blob), file);
    const size_t trailer_size = 7 + 64 + 1;
    if (ferror(file) || size > MAX_BYTES || size <= trailer_size || memchr(blob, 0, size))
        return false;
    char *trailer = blob + size - trailer_size;
    if (!valid_hash(blob, size - trailer_size, trailer, pin))
        return false;
    *trailer = '\0';

    char *cursor = blob;
    char *magic = take_line(&cursor);
    char *alphabet = take_line(&cursor);
    char *header = take_line(&cursor);
    if (!magic || strcmp(magic, "DUTABLE 1") || !alphabet ||
        strcmp(alphabet, "ALPHABET ARM RESET EDGE_BLUE EDGE_GOLD READ") || !header)
        return false;
    if (strncmp(header, "STATES ", 7) || header[7] < '1' || header[7] > '8' ||
        strncmp(header + 8, " INITIAL 0 POLLIN ", 18))
        return false;
    unsigned count = (unsigned)(header[7] - '0');
    const char *bits = header + 26;
    if (strlen(bits) != count)
        return false;
    for (unsigned i = 0; i < count; ++i) {
        if (bits[i] != '0' && bits[i] != '1')
            return false;
        pollin[i] = bits[i] == '1';
    }
    for (unsigned src = 0; src < count; ++src)
        for (enum symbol op = ARM; op < SYMBOL_COUNT; ++op)
            if (!parse_cell(take_line(&cursor), src, op, count))
                return false;
    return cursor == trailer;
}

static struct reply step(enum symbol op)
{
    const struct cell *c = &rows[state][op];
    state = c->target; /* Error outputs are also Mealy transitions. */
    return c->reply;
}

static void power_on(void)
{
    state = 0;
}

static bool ready(void)
{
    return pollin[state];
}

int main(int argc, char **argv)
{
    int opt;
    bool mute = false;
    const char *pin = NULL;
    while ((opt = getopt(argc, argv, "mp:")) != -1) {
        if (opt == 'm')
            mute = true;
        else if (opt == 'p')
            pin = optarg;
        else
            goto usage;
    }
    if (argc - optind != 1)
        goto usage;
    FILE *file = fopen(argv[optind], "rb");
    if (!file) {
        perror(argv[optind]);
        return 1;
    }
    bool valid = load_table(file, pin);
    if (fclose(file) || !valid) {
        fprintf(stderr, "%s: invalid or unreadable DUTABLE 1 file\n", argv[optind]);
        return 1;
    }
    const struct model model = { step, power_on, ready };
    return serve(&model, mute);
usage:
    fprintf(stderr, "usage: table_server [-m] [-p payload-sha256] table\n");
    return 2;
}
