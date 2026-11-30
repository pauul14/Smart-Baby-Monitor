/* V5 size check only (post-declaration deviation): PlatformIO's GCC lacks the ACLE SIMD intrinsics used by c9_net.c. */
#ifndef ARM_DSP_SHIM_H
#define ARM_DSP_SHIM_H
#include <stdint.h>
typedef int32_t int8x4_t;
typedef int32_t int16x2_t;
static inline int16x2_t __sxtb16(int8x4_t x)
{
    int32_t r;
    __asm__("sxtb16 %0, %1" : "=r"(r) : "r"(x));
    return r;
}
static inline int32_t __smlad(int16x2_t a, int16x2_t b, int32_t c)
{
    int32_t r;
    __asm__("smlad %0, %1, %2, %3" : "=r"(r) : "r"(a), "r"(b), "r"(c));
    return r;
}
#endif
