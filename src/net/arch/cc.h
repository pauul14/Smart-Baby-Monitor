/* arch/cc.h - lwIP compiler/platform glue (GCC, Cortex-M4, little endian). */
#ifndef BM_LWIP_ARCH_CC_H
#define BM_LWIP_ARCH_CC_H
#include <stdint.h>
#include <stdlib.h>
#define LWIP_NO_STDINT_H 0
#define LWIP_NO_INTTYPES_H 0
#define BYTE_ORDER LITTLE_ENDIAN
#define LWIP_PLATFORM_DIAG(x) do { } while (0)
void bm_lwip_assert(const char *msg, int line, const char *file);
#define LWIP_PLATFORM_ASSERT(x) bm_lwip_assert((x), __LINE__, __FILE__)
#endif
