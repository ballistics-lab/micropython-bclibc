# ruff: noqa

"""Run the natmod test suite (test_bclibc.py) against the FFI backend.

Usage (from repo root):
    python3 tests/test_ffi.py
    micropython tests/test_ffi.py

Environment variables:
    TINY_BCLIBC_SO        path to libtiny_bclibc.so
    TINY_BCLIBC_PRECISION single | double  (default: double)

Injects tiny_bclibc_mp_ffi as 'tiny_bclibc' before the test suite imports it,
so the full test_bclibc.py runs against the FFI backend without modification.
"""

import sys

_HERE   = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
_FFIMOD = _HERE + "/../ffimod"
sys.path.insert(0, _FFIMOD)

import _tiny_bclibc as _ffi_mod

sys.modules["tiny_bclibc"] = _ffi_mod

_test_path = _HERE + "/test_bclibc.py"
with open(_test_path) as _f:
    _src = _f.read()

exec(
    compile(_src, _test_path, "exec"), {"__file__": _test_path, "__name__": "__main__"}
)


# ── FFI-specific: the Request keeps its limit and step in real_t ─────────────────────────────────────────────────────
# (ffimod/_tiny_bclibc.py _REQ_DESC.)  With float32 Request fields a 25 m limit and a 5 m step were rounded separately and
# 5 * step landed above the limit: the row at the limit (the 6th) was dropped in the double-precision build.
if _ffi_mod.version() == "ffi-dp":
    _FT = 0.3048
    _shot = _ffi_mod.Shot(bc=0.31, weight_grain=168.0, diameter_inch=0.308, length_inch=1.2,
                          muzzle_velocity_fps=2750.0, sight_height_ft=0.125, twist_inch=11.0)
    _req = _ffi_mod.Request(range_limit_ft=25.0 / _FT, range_step_ft=5.0 / _FT, filter_flags=_ffi_mod.TRAJ_FLAG_RANGE)
    _rows, _ = _ffi_mod.integrate(_shot, _req)
    _last = _rows[-1][_ffi_mod.T_DISTANCE]
    if len(_rows) == 6 and abs(_last - 25.0 / _FT) < 1e-9:
        print("  PASS  FFI dp Request keeps the range limit exactly: 6 rows, last at {:.9f} ft".format(_last))
    else:
        print("  FAIL  FFI dp Request: {} rows (want 6), last at {} ft (want {})".format(len(_rows), _last, 25.0 / _FT))
        sys.exit(1)
