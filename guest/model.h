#ifndef UNDERSTUDY_MODEL_H
#define UNDERSTUDY_MODEL_H

#include <stdbool.h>

enum symbol { ARM, RESET, EDGE_BLUE, EDGE_GOLD, READ_SAMPLE, SYMBOL_COUNT };

struct reply {
    int error;           /* Zero, EBUSY for ARM, or EAGAIN for READ. */
    const char *sample;  /* A four-byte string literal for successful READ. */
};

struct model {
    struct reply (*step)(enum symbol);
    void (*rewind)(void);
    bool (*ready)(void);
};

int serve(const struct model *model, bool mute);

#endif
