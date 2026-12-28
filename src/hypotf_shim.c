/* hypotf for the usermod builds on bare-metal ports whose libm lacks it (the qemu port's MicroPython lib/libm: LinkError
 * `undefined reference to hypotf` at the bclibc ab68dd7 pin, whose canted-frame aiming calls it).  Weak, so a libm that has
 * hypotf (newlib on rp2/esp32, emscripten, MSVC/glibc/musl on hosted ports) is never replaced: the shim is compiled only
 * for GNU C on a non-Linux target, and a strong definition elsewhere wins over it.  The operands are sines/cosines and
 * products of them (|x| <= ~1), so the plain formula cannot overflow or underflow in a way that matters.  natmod does not
 * use this file (it has its own strong one in math_shim.c). */
#if defined(TINY_BCLIBC_SINGLE_PRECISION) && defined(__GNUC__) && !defined(__linux__) && !defined(__APPLE__)
#include <math.h>
__attribute__((weak)) float hypotf(float x, float y)
{
    return sqrtf(x * x + y * y);
}
#else
typedef int tiny_bclibc_hypotf_shim_unused; /* keep the translation unit non-empty */
#endif
