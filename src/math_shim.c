/* sincosf / sincos / hypotf shim.
 * GCC -O2 merges adjacent sinf()+cosf() / sin()+cos() calls into a single
 * sincosf / sincos call (GNU extension absent from fdlibm / musl libm_dbl).
 * -O0 prevents the compiler from doing the same to this wrapper itself,
 * which would cause infinite recursion. */
#pragma GCC optimize("O0")
#include <math.h>

#if defined(TINY_BCLIBC_SINGLE_PRECISION)
/* hypotf: tiny_bclibc's canted-frame aiming (bclibc ab68dd7 and later: set_aim, clip_bracket_to_reach) calls it, and MicroPython's
 * lib/libm (fdlibm routes: x64, x86, RISC-V, Xtensa) has no hypotf. The operands are sines/cosines and products of them
 * (|x| <= ~1), so the plain form cannot overflow or underflow in a way that matters. */
float hypotf(float x, float y)
{
    return sqrtf(x * x + y * y);
}

void sincosf(float x, float *s, float *c)
{
    *s = sinf(x);
    *c = cosf(x);
}
#else
void sincos(double x, double *s, double *c)
{
    *s = sin(x);
    *c = cos(x);
}
#endif
