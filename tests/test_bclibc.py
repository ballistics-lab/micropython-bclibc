# ruff: noqa

"""
tiny_bclibc natmod integration test.
Run with:
    micropython test_bclibc.py
or from repo root:
    /path/to/micropython micropython/test_bclibc.py
"""

import sys
import math
import array

_IS_MPY = sys.implementation.name == "micropython"

try:
    _HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
except NameError:
    _HERE = "."
sys.path.append(_HERE)

import tiny_bclibc as bc
from tiny_bclibc import Shot, Request, Wind, Config, DRAG_G1, DRAG_G7, DRAG_CUSTOM

# ── Custom drag table (same values as built-in G7) ────────────────────────
G7_MACH = array.array(
    "f",
    [
        0.00,
        0.05,
        0.10,
        0.15,
        0.20,
        0.25,
        0.30,
        0.35,
        0.40,
        0.45,
        0.50,
        0.55,
        0.60,
        0.65,
        0.70,
        0.725,
        0.75,
        0.775,
        0.80,
        0.825,
        0.85,
        0.875,
        0.90,
        0.925,
        0.95,
        0.975,
        1.0,
        1.025,
        1.05,
        1.075,
        1.10,
        1.125,
        1.15,
        1.20,
        1.25,
        1.30,
        1.35,
        1.40,
        1.50,
        1.55,
        1.60,
        1.65,
        1.70,
        1.75,
        1.80,
        1.85,
        1.90,
        1.95,
        2.00,
        2.05,
        2.10,
        2.15,
        2.20,
        2.25,
        2.30,
        2.35,
        2.40,
        2.45,
        2.50,
        2.55,
        2.60,
        2.65,
        2.70,
        2.75,
        2.80,
        2.85,
        2.90,
        2.95,
        3.00,
        3.10,
        3.20,
        3.30,
        3.40,
        3.50,
        3.60,
        3.70,
        3.80,
        3.90,
        4.00,
        4.20,
        4.40,
        4.60,
        4.80,
        5.00,
    ],
)
# G7 CD values match py_ballisticcalc.drag_tables.TableG7 exactly (84 points,
# including the 2.85/2.95 breakpoints and corrected supersonic-tail values --
# see src/drag_tables.h's 2026-09-14 correction comment: the previous 82-point
# table here and in drag_tables.h both carried a stale/wrong G7 tail, caught
# by cross-checking build_multibc() against a real py-ballisticcalc
# DragModelMultiBC() run).
G7_CD = array.array(
    "f",
    [
        0.1198,
        0.1197,
        0.1196,
        0.1194,
        0.1193,
        0.1194,
        0.1194,
        0.1194,
        0.1193,
        0.1193,
        0.1194,
        0.1193,
        0.1194,
        0.1197,
        0.1202,
        0.1207,
        0.1215,
        0.1226,
        0.1242,
        0.1266,
        0.1306,
        0.1368,
        0.1464,
        0.1660,
        0.2054,
        0.2993,
        0.3803,
        0.4015,
        0.4043,
        0.4034,
        0.4014,
        0.3987,
        0.3955,
        0.3884,
        0.3810,
        0.3732,
        0.3657,
        0.3580,
        0.3440,
        0.3376,
        0.3315,
        0.3260,
        0.3209,
        0.3160,
        0.3117,
        0.3078,
        0.3042,
        0.3010,
        0.2980,
        0.2951,
        0.2922,
        0.2892,
        0.2864,
        0.2835,
        0.2807,
        0.2779,
        0.2752,
        0.2725,
        0.2697,
        0.2670,
        0.2643,
        0.2615,
        0.2588,
        0.2561,
        0.2533,
        0.2506,
        0.2479,
        0.2451,
        0.2424,
        0.2368,
        0.2313,
        0.2258,
        0.2205,
        0.2154,
        0.2106,
        0.2060,
        0.2017,
        0.1975,
        0.1935,
        0.1861,
        0.1793,
        0.1730,
        0.1672,
        0.1618,
    ],
)

SHOT = Shot(
    bc=0.310,
    weight_grain=168.0,
    diameter_inch=0.308,
    length_inch=1.2,
    muzzle_velocity_fps=2750.0,
    sight_height_ft=0.125,
    twist_inch=11.0,
    temp_c=15.0,
    pressure_hpa=1013.25,
    altitude_ft=0.0,
    humidity=0.5,
    drag_type=DRAG_G7,
)

SHOT_CUSTOM = Shot(
    bc=0.310,
    weight_grain=168.0,
    diameter_inch=0.308,
    length_inch=1.2,
    muzzle_velocity_fps=2750.0,
    sight_height_ft=0.125,
    twist_inch=11.0,
    drag_type=DRAG_CUSTOM,
    drag_mach=G7_MACH,
    drag_cd=G7_CD,
)

REQUEST = Request(
    range_limit_ft=1500.0,
    range_step_ft=300.0,
    filter_flags=bc.TRAJ_FLAG_RANGE,
)

ZERO_DIST_FT = 300.0 * 3.28084  # 300 m in feet
ZERO_DIST_100M_FT = 100.0 * 3.28084  # 100 m in feet


_failures = 0


def _pass(name):
    print("  PASS  " + name)


def _fail(name, msg=""):
    global _failures
    _failures += 1
    print("  FAIL  " + name + (" — " + str(msg) if msg else ""))


# ── Tests ──────────────────────────────────────────────────────────────────────

print("=== bclibc natmod test ===")
print("version:", bc.version())

# -- Wind / Config namedtuple ---------------------------------------------------
print("\n--- Wind / Config namedtuple ---")
try:
    w = Wind(10.0, 1.5)
    if w.s.velocity_fps == 10.0 and w.s.until_distance_ft == 1e8:
        _pass("Wind (buf,s) — field access + defaults")
    else:
        _fail("Wind (buf,s)", (w.s.velocity_fps, w.s.until_distance_ft))
    cfg = Config(max_iterations=100)
    if cfg.s.max_iterations == 100 and cfg.s.step_multiplier == 0.5:
        _pass("Config (buf,s) — kwarg + defaults")
    else:
        _fail("Config (buf,s)", (cfg.s.max_iterations, cfg.s.step_multiplier))
    if _IS_MPY:
        import gc

        gc.collect()
        bw = gc.mem_alloc()
        winds = [Wind(float(i), 0.0) for i in range(100)]
        aw = gc.mem_alloc()
        del winds
        gc.collect()
        bc2 = gc.mem_alloc()
        cfgs = [Config() for _ in range(100)]
        ac = gc.mem_alloc()
        del cfgs
        gc.collect()
        _pass(
            "Wind RAM={} B/inst  Config RAM={} B/inst".format(
                (aw - bw) // 100, (ac - bc2) // 100
            )
        )
    else:
        import tracemalloc

        tracemalloc.start()
        winds = [Wind(float(i), 0.0) for i in range(100)]
        _, wpeak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        tracemalloc.start()
        cfgs = [Config() for _ in range(100)]
        _, cpeak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        del winds, cfgs
        _pass(
            "Wind RAM~{} B/inst  Config RAM~{} B/inst".format(
                wpeak // 100, cpeak // 100
            )
        )
except Exception as ex:
    _fail("Wind/Config namedtuple", ex)

# -- Integration (built-in G7) -------------------------------------------------
print("\n--- integrate (builtin G7, 1500 ft, step 300) ---")
try:
    rows, reason = bc.integrate(SHOT, REQUEST)
    if len(rows) >= 2:
        _pass("integrate — {} rows, stop reason {}".format(len(rows), reason))
    else:
        _fail("integrate", "expected >=2 rows, got " + str(len(rows)))
    print(
        "  {:>8s}  {:>8s}  {:>8s}  {:>8s}".format(
            "dist_ft", "vel_fps", "height_ft", "mach"
        )
    )
    for r in rows:
        print("  {:>8.0f}  {:>8.1f}  {:>8.3f}  {:>8.3f}".format(r[1], r[2], r[4], r[3]))
except Exception as ex:
    _fail("integrate", ex)

# -- Integration (custom array drag table) ------------------------------------
print("\n--- integrate (custom array G7, 1500 ft, step 300) ---")
try:
    rows2, reason2 = bc.integrate(SHOT_CUSTOM, REQUEST)
    if len(rows2) >= 2:
        _pass("integrate custom — {} rows, stop reason {}".format(len(rows2), reason2))
    else:
        _fail("integrate custom", "expected >=2 rows, got " + str(len(rows2)))
except Exception as ex:
    _fail("integrate custom", ex)

# -- find_zero_angle -----------------------------------------------------------
# Reference: py-ballisticcalc (G7 BC=0.310, 168gr, 2750fps, sight 1.5in, 300m zero)
#   0.002502148750322508 rad = 0.1434°
# Tolerance 1e-4 rad (0.006°) — tight enough to catch premature-convergence bugs
#   (e.g. FAST_ZERO_FIND with acc misused as angle tolerance returned 0.001362 rad, off by 0.0014)
_ZERO_300M_REF = 0.002502
_ZERO_300M_TOL = 1e-4
print("\n--- find_zero_angle (300 m zero) ---")
elev = None
try:
    elev = bc.find_zero_angle(SHOT, ZERO_DIST_FT)
    _pass(
        "find_zero_angle elev_rad={:.6f}  ({:.4f} deg)".format(elev, math.degrees(elev))
    )
    if abs(elev - _ZERO_300M_REF) > _ZERO_300M_TOL:
        _fail(
            "find_zero_angle value",
            "expected ~{:.6f} rad, got {:.6f} rad (diff={:.2e})".format(
                _ZERO_300M_REF, elev, abs(elev - _ZERO_300M_REF)
            ),
        )
except Exception as ex:
    _fail("find_zero_angle", ex)

# -- high-level zero / aim / fire ---------------------------------------------
print("\n--- zero / aim / fire (300 m zero) ---")
try:
    zero_angle = bc.zero(SHOT, ZERO_DIST_FT)
    hold, windage, zero = bc.aim(SHOT, ZERO_DIST_FT)
    fired_rows, fired_reason = bc.fire(SHOT, Request(range_limit_ft=ZERO_DIST_FT, range_step_ft=ZERO_DIST_FT))
    _pass("zero elev_rad={:.6f}  point_dist_ft={:.3f}".format(zero_angle, zero[1]))
    if abs(zero_angle - _ZERO_300M_REF) > _ZERO_300M_TOL:
        _fail("zero angle", "expected ~{:.6f} rad, got {:.6f} rad".format(_ZERO_300M_REF, zero_angle))
    if abs(zero[1] - ZERO_DIST_FT) > 1e-3:
        _fail("aim distance", "expected {:.3f} ft, got {:.3f} ft".format(ZERO_DIST_FT, zero[1]))
    if abs(hold) > _ZERO_300M_TOL:
        _fail("aim hold", "expected zero hold after zero(), got {:.6f} rad".format(hold))
    if not fired_rows:
        _fail("fire", "expected at least one trajectory row")
except Exception as ex:
    _fail("zero / aim / fire", ex)

# -- find_zero_angle at 100 m -------------------------------------------------
print("\n--- find_zero_angle (100 m zero) ---")
try:
    elev_100m = bc.find_zero_angle(SHOT, ZERO_DIST_100M_FT)
    elev_100m_mrad = math.degrees(elev_100m) * math.pi / 180 * 1000  # rad → mrad
    _pass(
        "find_zero_angle 100m  elev_rad={:.6f}  ({:.4f} deg  {:.2f} mrad)".format(
            elev_100m, math.degrees(elev_100m), elev_100m_mrad
        )
    )
    # At 100 m the barrel must be tilted slightly upward
    if elev_100m <= 0:
        _fail(
            "find_zero_angle 100m",
            "elevation must be positive, got {}".format(elev_100m),
        )
except Exception as ex:
    _fail("find_zero_angle 100m", ex)

# -- find_apex (needs non-zero barrel elevation) ------------------------------
print("\n--- find_apex (zeroed shot) ---")
try:
    _elev = elev if elev is not None else 0.002442
    zeroed = Shot(
        bc=0.310,
        weight_grain=168.0,
        diameter_inch=0.308,
        length_inch=1.2,
        muzzle_velocity_fps=2750.0,
        sight_height_ft=0.125,
        twist_inch=11.0,
        barrel_elevation_rad=_elev,
        drag_type=DRAG_G7,
    )
    apex = bc.find_apex(zeroed)
    _pass("find_apex dist_ft={:.1f}  height_ft={:.1f}".format(apex[1], apex[4]))
except Exception as ex:
    _fail("find_apex", ex)

# -- find_apex status 5 (bclibc #67): a barrel elevation <= 0 is an invalid argument -----------------------
# tiny_bclibc_find_apex returns TINY_BCLIBC_ERR_INVALID_ARG (it returned OK / runtime before); every wrapper raises
# ValueError for it, as for the other invalid-argument statuses.
print("\n--- find_apex rejects barrel elevation <= 0 ---")
for _el in (0.0, -0.01):
    try:
        bc.find_apex(
            Shot(
                bc=0.310,
                weight_grain=168.0,
                diameter_inch=0.308,
                length_inch=1.2,
                muzzle_velocity_fps=2750.0,
                sight_height_ft=0.125,
                twist_inch=11.0,
                barrel_elevation_rad=_el,
                drag_type=DRAG_G7,
            )
        )
        _fail("find_apex elevation {}".format(_el), "no error for an elevation <= 0")
    except ValueError as ex:
        _pass("find_apex elevation {} -> ValueError: {}".format(_el, ex))
    except Exception as ex:
        _fail("find_apex elevation {}".format(_el), "expected ValueError, got {!r}".format(ex))

# -- Ridder-only zero searches (tiny_bclibc_find_zero_angle_ridder / _find_zero_point_ridder) ---------------
print("\n--- find_zero_angle_ridder / zero_point_ridder (300 m zero) ---")
try:
    _ra = bc.find_zero_angle_ridder(SHOT, ZERO_DIST_FT)
    if abs(_ra - _ZERO_300M_REF) > _ZERO_300M_TOL:
        _fail("find_zero_angle_ridder value", "expected ~{:.6f} rad, got {:.6f} rad".format(_ZERO_300M_REF, _ra))
    else:
        _pass("find_zero_angle_ridder elev_rad={:.6f}".format(_ra))
    _za, _zp = bc.zero_point_ridder(SHOT, ZERO_DIST_FT)
    if abs(_za - _ZERO_300M_REF) > _ZERO_300M_TOL or abs(_zp[1] - ZERO_DIST_FT) > 1e-2:
        _fail("zero_point_ridder", "angle {:.6f} rad, point at {:.3f} ft (want {:.3f})".format(_za, _zp[1], ZERO_DIST_FT))
    else:
        _pass("zero_point_ridder elev_rad={:.6f}  point_dist_ft={:.3f}".format(_za, _zp[1]))
except Exception as ex:
    _fail("find_zero_angle_ridder / zero_point_ridder", ex)

# the Ridder-only search takes no Newton shortcut: a target beyond the maximum range is an error (ValueError)
try:
    bc.find_zero_angle_ridder(SHOT, 1.0e7)
    _fail("find_zero_angle_ridder out of range", "no error for a target of 1e7 ft")
except ValueError as ex:
    _pass("find_zero_angle_ridder out of range -> ValueError: {}".format(ex))
except Exception as ex:
    _fail("find_zero_angle_ridder out of range", "expected ValueError, got {!r}".format(ex))

# -- integrate_at --------------------------------------------------------------
print("\n--- integrate_at (POS_X = 1000 ft) ---")
try:
    raw, full = bc.integrate_at(SHOT, bc.INTERP_POS_X, 1000.0)
    _pass("integrate_at dist_ft={:.1f}  vel_fps={:.1f}".format(full[1], full[2]))
except Exception as ex:
    _fail("integrate_at", ex)


# -- integrate_stream ----------------------------------------------------------
print("\n--- integrate_stream (collect all points) ---")
try:
    collected = []
    total_s, reason_s = bc.integrate_stream(
        SHOT, REQUEST, lambda row: collected.append(row)
    )
    rows_ref, _ = bc.integrate(SHOT, REQUEST)
    if len(collected) == len(rows_ref):
        _pass("integrate_stream — {} points (total={})".format(len(collected), total_s))
    else:
        _fail(
            "integrate_stream",
            "stream={} vs integrate={}".format(len(collected), len(rows_ref)),
        )
except Exception as ex:
    _fail("integrate_stream", ex)

print("\n--- integrate_stream (stop when energy < 1000 ft·lbf, 5 km range) ---")
try:
    REQ_5KM = Request(
        range_limit_ft=5000.0 * 3.28084,
        range_step_ft=300.0 * 3.28084,
        filter_flags=bc.TRAJ_FLAG_RANGE,
    )
    T_ENERGY = bc.T_ENERGY
    stopped_at = [None]
    count_e = [0]

    def _cb_energy(row):
        count_e[0] += 1
        if row[T_ENERGY] < 1000.0:
            stopped_at[0] = row[bc.T_DISTANCE]
            return True

    _, reason_e = bc.integrate_stream(SHOT, REQ_5KM, _cb_energy)
    if reason_e == 5 and stopped_at[0] is not None:
        _pass(
            "integrate_stream stop — energy<1000 at {:.0f} ft after {} pts".format(
                stopped_at[0], count_e[0]
            )
        )
    else:
        _fail(
            "integrate_stream stop",
            "reason={} stopped_at={}".format(reason_e, stopped_at[0]),
        )
except Exception as ex:
    _fail("integrate_stream stop", ex)

# -- MultiBC (multi-point BC drag curve builder) --------------------------------
print("\n--- MultiBC ---")
try:
    # Single BC point => constant divisor everywhere => output must equal the
    # reference table exactly (division by 1.0 is a no-op). Also exercises
    # both drag_type values, per the backlog requirement to cover G1 and G7,
    # not just one.
    mach_g7, cd_g7, n_g7 = bc.MultiBC([(1.0, 1.0)], drag_type=DRAG_G7)
    mach_g7_arr = array.array("f", mach_g7)
    cd_g7_arr = array.array("f", cd_g7)
    if n_g7 == len(G7_MACH):
        _pass("MultiBC G7 identity — count={}".format(n_g7))
    else:
        _fail(
            "MultiBC G7 identity count",
            "expected {}, got {}".format(len(G7_MACH), n_g7),
        )
    ok = True
    for i in range(n_g7):
        if (
            abs(mach_g7_arr[i] - G7_MACH[i]) > 1e-6
            or abs(cd_g7_arr[i] - G7_CD[i]) > 1e-6
        ):
            ok = False
            _fail(
                "MultiBC G7 identity value @{}".format(i),
                "mach {} vs {}, cd {} vs {}".format(
                    mach_g7_arr[i], G7_MACH[i], cd_g7_arr[i], G7_CD[i]
                ),
            )
            break
    if ok:
        _pass("MultiBC G7 identity — values match reference table exactly")
except Exception as ex:
    _fail("MultiBC G7 identity", ex)

try:
    # Non-trivial interpolation: BC rises linearly 1.0 (Mach 0) -> 2.0 (Mach 5),
    # so at the reference table's Mach=1.0 point (Cd=0.3803),
    # bc_interp(1.0) = 1.0 + 1.0/5.0 = 1.2, expected cd = 0.3803 / 1.2.
    mach_i, cd_i, n_i = bc.MultiBC([(0.0, 1.0), (5.0, 2.0)], drag_type=DRAG_G7)
    mach_i_arr = array.array("f", mach_i)
    cd_i_arr = array.array("f", cd_i)
    idx_mach1 = None
    for i in range(n_i):
        if abs(mach_i_arr[i] - 1.0) < 1e-6:
            idx_mach1 = i
            break
    if idx_mach1 is None:
        _fail("MultiBC G7 interpolation", "Mach=1.0 point not found in output")
    else:
        cv = cd_i_arr[idx_mach1]
        expected = 0.3803 / 1.2
        if abs(cv - expected) < 1e-4:
            _pass(
                "MultiBC G7 interpolation @Mach=1.0 — cd={:.5f} (expected {:.5f})".format(
                    cv, expected
                )
            )
        else:
            _fail(
                "MultiBC G7 interpolation @Mach=1.0",
                "got {:.5f}, expected {:.5f}".format(cv, expected),
            )
except Exception as ex:
    _fail("MultiBC G7 interpolation", ex)

try:
    # G1 table: same identity check (single BC point), checked at the
    # first/last points only since this file doesn't carry a literal G1
    # array the way it does for G7 above. Values read directly from
    # src/drag_tables.h's g1_mach/g1_cd.
    mach_g1, cd_g1, n_g1 = bc.MultiBC([(1.0, 1.0)], drag_type=DRAG_G1)
    mach_g1_arr = array.array("f", mach_g1)
    cd_g1_arr = array.array("f", cd_g1)
    if (
        abs(mach_g1_arr[0] - 0.00) < 1e-6
        and abs(cd_g1_arr[0] - 0.2629) < 1e-6
        and abs(mach_g1_arr[n_g1 - 1] - 5.00) < 1e-6
        and abs(cd_g1_arr[n_g1 - 1] - 0.4988) < 1e-6
    ):
        _pass("MultiBC G1 identity — count={}, endpoints match".format(n_g1))
    else:
        _fail(
            "MultiBC G1 identity",
            "endpoints m0={} c0={} mlast={} clast={}".format(
                mach_g1_arr[0],
                cd_g1_arr[0],
                mach_g1_arr[n_g1 - 1],
                cd_g1_arr[n_g1 - 1],
            ),
        )
    if n_g1 != n_g7:
        _pass(
            "MultiBC G1 vs G7 table length differs as expected ({} vs {})".format(
                n_g1, n_g7
            )
        )
    else:
        _fail(
            "MultiBC G1 vs G7 table length",
            "expected different lengths, both were {}".format(n_g1),
        )
except Exception as ex:
    _fail("MultiBC G1 identity", ex)

try:
    # Feed the result straight into Shot()'s fast byte-copy path and confirm
    # it integrates without error (end-to-end plumbing check).
    mach_mb, cd_mb, n_mb = bc.MultiBC([(1.0, 1.0)], drag_type=DRAG_G7)
    shot_mb = Shot(
        bc=1.0,
        weight_grain=168.0,
        diameter_inch=0.308,
        length_inch=1.2,
        muzzle_velocity_fps=2750.0,
        sight_height_ft=0.125,
        twist_inch=11.0,
        drag_type=DRAG_CUSTOM,
        drag_mach=mach_mb,
        drag_cd=cd_mb,
        drag_count=n_mb,
    )
    rows_mb, reason_mb = bc.integrate(shot_mb, REQUEST)
    if len(rows_mb) >= 2:
        _pass("MultiBC -> Shot() -> integrate — {} rows".format(len(rows_mb)))
    else:
        _fail(
            "MultiBC -> Shot() -> integrate",
            "expected >=2 rows, got {}".format(len(rows_mb)),
        )
except Exception as ex:
    _fail("MultiBC -> Shot() -> integrate", ex)

# -- RAM usage during 3 km trajectory (100 m step) ----------------------------
print("\n--- RAM: integrate 3 km / 100 m step ---")
try:
    REQ_3KM = Request(
        range_limit_ft=3000.0 * 3.28084,
        range_step_ft=100.0 * 3.28084,
        filter_flags=bc.TRAJ_FLAG_RANGE,
    )
    if _IS_MPY:
        import gc

        gc.collect()
        mem_before = gc.mem_alloc()
        rows_3km, _ = bc.integrate(SHOT, REQ_3KM)
        mem_after = gc.mem_alloc()
        gc.collect()
        mem_after_gc = gc.mem_alloc()
        _pass(
            "integrate 3 km — {} rows  alloc={} B  alloc_after_gc={} B".format(
                len(rows_3km), mem_after - mem_before, mem_after_gc - mem_before
            )
        )
        print(
            "  mem_before={} B  mem_peak={} B  mem_after_gc={} B".format(
                mem_before, mem_after, mem_after_gc
            )
        )
    else:
        import tracemalloc

        tracemalloc.start()
        rows_3km, _ = bc.integrate(SHOT, REQ_3KM)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        _pass("integrate 3 km — {} rows  peak~{} B".format(len(rows_3km), peak))
except Exception as ex:
    _fail("RAM integrate 3 km", ex)

# -- start row and terminal row (bclibc #68) -----------------------------------
# integrate / integrate_stream always record the start row (flag 0 when no range / time step is asked for) and end a flight
# stopped on a limit (here cMinimumVelocity) with a terminal row of its own, flag 0, at the event.  A flight that reaches the
# range limit has no terminal row.  A wrapper that appended the row itself, or dropped the start row, fails here.
print("\n--- start row / terminal row ---")
_TERM_MIN_VELOCITY = 2  # TINY_BCLIBC_TERM_MINIMUM_VELOCITY_REACHED
_TERM_RANGE = 1  # TINY_BCLIBC_TERM_TARGET_RANGE_REACHED
_LIM = 1500.0
try:
    shot_lim = Shot(
        bc=0.310, weight_grain=168.0, diameter_inch=0.308, length_inch=1.2, muzzle_velocity_fps=2750.0,
        sight_height_ft=0.125, twist_inch=11.0, drag_type=DRAG_G7, config=Config(minimum_velocity=_LIM),
    )
    req_lim = Request(range_limit_ft=20000.0, range_step_ft=300.0, filter_flags=bc.TRAJ_FLAG_RANGE)
    rows_l, reason_l = bc.integrate(shot_lim, req_lim)
    last, prev = rows_l[-1], rows_l[-2]
    flags = [r[bc.T_FLAG] for r in rows_l]
    ok = (
        reason_l == _TERM_MIN_VELOCITY
        and flags[0] == bc.TRAJ_FLAG_RANGE
        and flags[-1] == 0
        and all(f == bc.TRAJ_FLAG_RANGE for f in flags[:-1])
        and last[bc.T_TIME] > prev[bc.T_TIME]
        and last[bc.T_DISTANCE] > prev[bc.T_DISTANCE]
        and abs(last[bc.T_VELOCITY] - _LIM) < 1.0
        and prev[bc.T_VELOCITY] > _LIM
    )
    if ok:
        _pass("limit stop: {} rows, terminal row flag 0 at v={:.2f} fps, reason {}".format(len(rows_l), last[bc.T_VELOCITY], reason_l))
    else:
        _fail("limit stop terminal row", "reason={} flags={} last={} prev={}".format(reason_l, flags, last, prev))
    got = []
    total_l, reason_s = bc.integrate_stream(shot_lim, req_lim, lambda r: got.append(r) and False)
    if total_l == len(rows_l) and reason_s == reason_l and got[-1][bc.T_FLAG] == 0 and got[-1][bc.T_TIME] == last[bc.T_TIME]:
        _pass("limit stop: integrate_stream delivers the terminal row last (total={})".format(total_l))
    else:
        _fail("limit stop stream", "total={} rows={} reason={}/{}".format(total_l, len(rows_l), reason_s, reason_l))
    rows_r, reason_r = bc.integrate(SHOT, Request(range_limit_ft=600.0, range_step_ft=300.0, filter_flags=bc.TRAJ_FLAG_RANGE))
    if reason_r == _TERM_RANGE and len(rows_r) == 3 and rows_r[-1][bc.T_FLAG] == bc.TRAJ_FLAG_RANGE:
        _pass("range limit: 3 rows, no terminal row (the last one is the range row)")
    else:
        _fail("range limit rows", "reason={} flags={}".format(reason_r, [r[bc.T_FLAG] for r in rows_r]))
    # no range step, no time step: only the start row (flag 0) and, on a limit stop, the terminal row
    req0 = Request(range_limit_ft=20000.0, range_step_ft=0.0, time_step=0.0, filter_flags=0)
    rows_0, reason_0 = bc.integrate(shot_lim, req0)
    if (
        reason_0 == _TERM_MIN_VELOCITY
        and len(rows_0) == 2
        and rows_0[0][bc.T_TIME] == 0.0
        and rows_0[0][bc.T_FLAG] == 0
        and rows_0[1][bc.T_FLAG] == 0
        and abs(rows_0[1][bc.T_VELOCITY] - _LIM) < 1.0
    ):
        _pass("no step: start row + terminal row (2 rows)")
    else:
        _fail("no step rows", "reason={} rows={}".format(reason_0, rows_0))
    rows_00, reason_00 = bc.integrate(SHOT, Request(range_limit_ft=300.0, range_step_ft=0.0, filter_flags=0))
    if reason_00 == _TERM_RANGE and len(rows_00) == 1 and rows_00[0][bc.T_TIME] == 0.0 and rows_00[0][bc.T_FLAG] == 0:
        _pass("no step, range limit: the start row only")
    else:
        _fail("no step start row", "reason={} rows={}".format(reason_00, rows_00))
except Exception as ex:
    _fail("start row / terminal row", ex)

print("\n=== done ===")
if _failures:
    print("{} test(s) FAILED".format(_failures))
    sys.exit(_failures)
