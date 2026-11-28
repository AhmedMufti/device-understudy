#ifndef UNDERSTUDY_DEVICE_H
#define UNDERSTUDY_DEVICE_H

#include <devctl.h>

#define DEVICE_PATH "/dev/understudy0"
typedef char sample_t[4];
#define DCMD_US_ARM    __DION(_DCMD_MISC, 0x80)
#define DCMD_US_RESET  __DION(_DCMD_MISC, 0x81)
#define DCMD_US_EDGE   __DIOT(_DCMD_MISC, 0x82, sample_t)
/* Lab-only power cycle, independent of the learned RESET transition. */
#define DCMD_US_REWIND __DION(_DCMD_MISC, 0x83)

#endif
