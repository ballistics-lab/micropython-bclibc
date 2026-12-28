# ruff: noqa
"""Convergence of tiny_bclibc (through this repository's Python API) with the Python spec.

The fixture ``convergence.json`` (bclibc ``tests/convergence/``, schema 1; see the README there) holds shots and, for every
integration method and operation, the numbers the pure-Python engines of py_ballisticcalc produce, with the tolerance each
must meet.  This script builds every shot from the fixture's raw units (its own conversion, no shared code), runs the
operations of the SUPPORT matrix below through ``tiny_bclibc`` and compares row by row.  A case that fails is a
disagreement between the C core (or this wrapper) and the spec: do not loosen a tolerance to hide it, report it.

Runs on MicroPython (unix port) and on CPython (3.8+), against whichever backend ``import tiny_bclibc`` resolves to:

    # FFI backend, double precision (libtiny_bclibc.so built by `make -C ffimod x64`); the reference run
    TINY_BCLIBC_SO=$PWD/ffimod/build/x64_dp/libtiny_bclibc.so \\
    MICROPYPATH=ffimod/build/x64_dp micropython -X heapsize=32M tests/test_convergence.py
    PYTHONPATH=ffimod/build/x64_dp python3 tests/test_convergence.py        # same wrapper through ffimod/{ffi,uctypes}.py
    # natmod (.mpy, always single precision), as tests/test_bclibc.py is run in natmod.yml
    ln -sf ../natmod/build/x64/tiny_bclibc.mpy tests/tiny_bclibc.mpy && micropython -X heapsize=32M tests/test_convergence.py

    The fixture is 1.9 MB of JSON and is parsed whole: the unix port needs `-X heapsize=16M` or more (the default heap
    raises MemoryError while parsing; 6M was enough in a local run, CI uses 32M).  A port with a small fixed heap cannot
    run this file; use the unix port.

Where the fixture is looked for: ``$BCLIBC_CONVERGENCE_DIR`` (a directory with ``convergence.json``), else the bclibc
submodule of this repository (``bclibc/tests/convergence``).  A missing fixture skips the run (exit 0, with the reason);
with ``CI`` set it fails (exit 1) so that CI can never skip silently.

Which build this covers: the GATE is the double-precision build (FFI backend, ``libtiny_bclibc.so`` compiled without
TINY_BCLIBC_SINGLE_PRECISION, ``tiny_bclibc.version()`` ends in ``-dp``).  The natmod .mpy is always single precision
(natmod/Makefile: -DTINY_BCLIBC_SINGLE_PRECISION -DTINY_BCLIBC_FAST_ZERO_FIND).  A single-precision backend (``-sp``) is run
and reported with the same numbers, but is NOT gated unless ``BCLIBC_CONVERGENCE_STRICT=1``: float32 cannot meet the
absolute floors of the ``adaptive`` class (1e-6 rad on an angle that is ~0 at an apex / a zero point; observed 1.3e-6 ..
8e-6), and the order of flagged rows inside one wide step depends on where float32 puts the step boundaries.  Nothing is
loosened: the failing numbers are printed.

Exit status: 0 when every supported case passes (or is a known, still-failing finding), 1 otherwise.
"""

import json
import math
import os
import sys

ENV_DIR = "BCLIBC_CONVERGENCE_DIR"
FIXTURE_NAME = "convergence.json"
SUPPORTED_SCHEMA = 1
IN_CI = (os.getenv("CI") or "").lower() in ("1", "true", "yes")

FT = 0.3048  # metre -> foot, the exact definition


def _here():
    f = __file__
    return f[: f.rfind("/")] if "/" in f else "."


def fixture_path():
    d = os.getenv(ENV_DIR)
    if d:
        return d + "/" + FIXTURE_NAME
    return _here() + "/../bclibc/tests/convergence/" + FIXTURE_NAME


# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# SUPPORT MATRIX (method x operation x shot option).  Every fixture case falls in exactly one cell; an unsupported cell
# is an explicit skip with its reason, a supported cell is compared at the tolerances of its class.  The matrix is
# asserted against the fixture and against the module (see check_matrix), so it cannot drift silently.
# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
#
# tiny_bclibc is a subset of bclibc: ONE integrator for trajectories, the adaptive Tsitouras 5(4)
# (tiny_bclibc_integrate/_stream/_at, README "Implements Tsitouras 5(4) adaptive RK45 integration").  Fixed-step RK4 exists
# only inside the zero/apex/max-range searches and is not selectable.  Config has no integrator selector.
METHODS = {
    "tsitouras": None,
    "euler": "tiny_bclibc has no Euler integrator (only Tsitouras; RK4 is internal to the searches)",
    "rk4": "RK4 is not selectable in tiny_bclibc (internal to the zero/apex/max-range searches only)",
    "verlet": "tiny_bclibc has no velocity-Verlet integrator",
    "rkck": "tiny_bclibc has no Cash-Karp integrator any more (replaced by Tsitouras, see its README)",
    "dopri": "tiny_bclibc has no Dormand-Prince integrator",
}

# (op -> reason, or None = supported).  `find_zero_angle` / `find_zero_point` of the fixture are the Ridder-only searches
# (params `lofted`): run through the wrapper's find_zero_angle_ridder / zero_point_ridder (tiny_bclibc_find_zero_angle_ridder
# / _find_zero_point_ridder; the wrapper's find_zero_angle / zero_point are the Newton-first searches = the fixture's
# `zero_angle` / `zero_point` ops).  tiny_bclibc has no lofted search: a case with `lofted` true is an explicit skip, see
# case_skip_reason.
OPS = {
    "integrate": None,
    "integrate_raw_at": None,
    "find_apex": None,
    "find_max_range": None,
    "zero_angle": None,
    "zero_point": None,
    "find_zero_angle": None,
    "find_zero_point": None,
}
LOFTED_REASON = "tiny_bclibc has no lofted zero search (only the low trajectory: tiny_bclibc_find_zero_*_ridder)"


def case_skip_reason(case):
    """Why this case is not run on tiny_bclibc (None = it is)."""
    if case["method"] != "tsitouras":
        return METHODS[case["method"]]
    if case["op"] in ("find_zero_angle", "find_zero_point") and case["params"].get("lofted"):
        return LOFTED_REASON
    return OPS[case["op"]]

# Shot options.  Every option of the fixture's 24 shots is expressible through the API (look angle, cant, relative angle /
# hold, winds with segments, custom drag, left twist, vacuum, altitude, config gravity / minimum velocity, powder
# sensitivity folded into the muzzle velocity by the caller, as the fixture prescribes).  Coriolis is excluded by the
# fixture.  Limits of the wrapper that a shot must respect, else it is skipped with a reason:
MAX_WINDS = 16
MAX_DRAG_POINTS = 128  # ffimod/_tiny_bclibc.py reads at most 128 custom drag points (natmod/usermod: 200)
# `config` keys the Config() constructor can set (core name -> Config keyword); any other key skips the shot.
CONFIG_KEYS = {
    "cStepMultiplier": "step_multiplier",
    "cZeroFindingAccuracy": "zero_finding_accuracy",
    "cMinimumVelocity": "minimum_velocity",
    "cMaximumDrop": "maximum_drop",
    "cMaxIterations": "max_iterations",
    "cGravityConstant": "gravity_constant",
    "cMinimumAltitude": "minimum_altitude",
}

# Every public callable of the wrapper, each with its place in the matrix.  check_matrix fails on a public callable that is not
# here (a new search / integrator / lofted variant = a new operation the matrix has to decide on: add it to OPS / METHODS and
# run_case, or to this set with a reason) and on one that disappeared.  Helpers that are not operations of the fixture:
# `zero` / `aim` / `fire` (built on zero_point / integrate), `integrate_stream` (the same integrator, a callback per row),
# MultiBC / build_multibc (drag tables), Config / Shot / Request / Wind (constructors), bench* (FLOPS loops), version.
API_OPS = {
    "integrate",
    "integrate_at",
    "integrate_stream",
    "find_apex",
    "find_max_range",
    "find_zero_angle",  # Newton search with Ridder fallback = the fixture's `zero_angle`
    "zero_point",  # = `zero_point`
    "find_zero_angle_ridder",  # = `find_zero_angle`
    "zero_point_ridder",  # = `find_zero_point`
}
API_HELPERS = {
    "zero", "aim", "fire", "version", "build_multibc", "MultiBC", "Config", "Shot", "Request", "Wind",
    "bench", "bench_lat_dp", "bench_lat_sp", "bench_thr_dp", "bench_thr_sp", "bench_peak_dp", "bench_peak_sp",
    "const",  # leaked by the merged natmod facade (micropython.const), not API
}

# key of `integrate_raw_at` -> the module's INTERP_* constant name
RAW_KEYS = {
    "time": "INTERP_TIME",
    "mach": "INTERP_MACH",
    "position.x": "INTERP_POS_X",
    "position.y": "INTERP_POS_Y",
    "position.z": "INTERP_POS_Z",
    "velocity.x": "INTERP_VEL_X",
    "velocity.y": "INTERP_VEL_Y",
    "velocity.z": "INTERP_VEL_Z",
}

# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Known disagreements with the spec (findings).  A mismatch inside a finding does not fail the run; it is asserted by
# the STRICT-xfail pass: while the core still disagrees the case is "xfailed", and the moment it agrees the run fails
# (XPASS strict) so that the entry gets deleted.  Nothing is hidden by a looser tolerance.  Empty FINDINGS to see them
# as plain failures.
# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
#   id, reason, applies(case) -> bool, covers(mismatch_path) -> bool, proof(actual, case, doc) -> bool
# `proof` must show, from the numbers themselves, that the finding (and nothing else) explains the mismatch; without it the
# mismatch stays unexplained and fails.
#
# At bclibc 6d62dbd the flight itself ends AT the event (#64), the flagged rows of one step are in time order (#66) and the raw
# `mach` is the speed of sound (#65): those findings and the consumer-side adaptation are gone.  One finding is left.


def _terminal_row_missing(actual, case, doc):
    """tiny returned the rows of the spec except its last one, which is the terminal row (flag 0) of a limit stop."""
    exp = case["expected"]["rows"]
    got = actual["rows"]
    if len(got) != len(exp) - 1 or exp[-1]["flag"] != 0:
        return False
    out = []
    compare({"rows": got}, {"rows": exp[:-1]}, "", doc, doc["tolerances"][case["tolerance"]], out)
    return not out


FINDINGS = [
    (
        "tiny-no-terminal-row",
        "a flight that ends on cMinimumAltitude / cMinimumVelocity ends the spec's table with a terminal row (flag 0) at the event "
        "(steep_down_45: 1.0625 s, -1500.4 ft; min_velocity_stop: 1.58875 s, 1199.93 fps). Since bclibc #64 tiny_bclibc stops AT "
        "the event too and every other row is the spec's, but tiny_bclibc_integrate still writes NO terminal row (5 rows vs 6, "
        "9 vs 10; reason 4 / 2): the terminal state is only out_final_raw of tiny_bclibc_integrate_stream (the C identity test "
        "pops bclibc's terminal row before comparing)",
        lambda c: c["op"] == "integrate" and c["shot"] in ("steep_down_45", "min_velocity_stop") and c["tolerance"] == "adaptive",
        lambda path: path.startswith(".rows"),
        _terminal_row_missing,
    ),
]


# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Shot spec -> tiny_bclibc objects
# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────


def exact_direction(look, cant_cos, cant_sin, pitch):
    """(elevation, azimuth) of a barrel pitched by `pitch` in a sight plane canted by c, look angle `look`
    (py_ballisticcalc.shot._exact_direction; the same frame as tiny's set_aim)."""
    if cant_sin == 0.0:
        return look + pitch, 0.0
    cos_r, sin_r = math.cos(pitch), math.sin(pitch)
    x = math.cos(look) * cos_r - math.sin(look) * sin_r * cant_cos
    y = math.sin(look) * cos_r + math.cos(look) * sin_r * cant_cos
    z = sin_r * cant_sin
    return math.atan2(y, math.sqrt(x * x + z * z)), math.atan2(z, x)


def shot_skip_reason(spec):
    """None if the shot is expressible through the API, else why not."""
    b = spec["bullet"]
    if b["drag_model"] == "custom" and len(b["drag_table"]) > MAX_DRAG_POINTS:
        return "custom drag table has %d > %d points" % (len(b["drag_table"]), MAX_DRAG_POINTS)
    if len(spec["winds"]) > MAX_WINDS:
        return "%d wind segments > %d" % (len(spec["winds"]), MAX_WINDS)
    for k in spec["config"]:
        if k not in CONFIG_KEYS:
            return "config key %s cannot be set through Config()" % k
    return None


def build_shot(bc, spec):
    b = spec["bullet"]
    p = spec["powder"]
    mv = spec["muzzle_velocity_mps"]
    if p["use_sensitivity"]:
        # Ammo layer of the spec: mv + mv * temp_modifier * (powder_temp - baseline) / 15
        mv = mv + mv * p["temp_modifier_per_15c"] * (spec["atmo"]["powder_temp_c"] - p["baseline_powder_temp_c"]) / 15.0
    w = spec["weapon"]
    a = spec["atmo"]
    look = math.radians(spec["look_angle_deg"])
    cant = math.radians(spec["cant_deg"])
    pitch = math.radians(w["zero_elevation_deg"] + spec["relative_angle_deg"])
    elev, azim = exact_direction(look, math.cos(cant), math.sin(cant), pitch)

    cfg = bc.Config(**{CONFIG_KEYS[k]: v for k, v in spec["config"].items()})
    winds = []
    for x in spec["winds"]:
        until = 1e8 if x["until_m"] is None else x["until_m"] / FT
        winds.append(
            bc.Wind(
                velocity_fps=x["speed_mps"] / FT,
                direction_from_rad=math.radians(x["direction_from_deg"]),
                until_distance_ft=until,
            )
        )
    kw = {}
    if b["drag_model"] == "G1":
        kw["drag_type"] = bc.DRAG_G1
    elif b["drag_model"] == "G7":
        kw["drag_type"] = bc.DRAG_G7
    else:
        kw["drag_type"] = bc.DRAG_CUSTOM
        kw["drag_mach"] = [t[0] for t in b["drag_table"]]
        kw["drag_cd"] = [t[1] for t in b["drag_table"]]
    return bc.Shot(
        bc=b["bc"],
        weight_grain=b["weight_gr"],
        diameter_inch=b["diameter_in"],
        length_inch=b["length_in"],
        muzzle_velocity_fps=mv / FT,
        sight_height_ft=w["sight_height_in"] / 12.0,
        twist_inch=w["twist_in"],
        temp_c=a["temperature_c"],
        pressure_hpa=a["pressure_hpa"],
        altitude_ft=a["altitude_m"] / FT,
        humidity=a["humidity_pct"],  # percent (0 or >= 5); the core divides a value > 1 by 100
        look_angle_rad=look,
        barrel_elevation_rad=elev,
        barrel_azimuth_rad=azim,
        cant_angle_rad=cant,
        winds=winds,
        config=cfg,
        **kw
    )


ROW_FIELDS = (
    ("time", "T_TIME"),
    ("distance", "T_DISTANCE"),
    ("height", "T_HEIGHT"),
    ("slant_height", "T_SLANT_HEIGHT"),
    ("drop_angle", "T_DROP_ANGLE"),
    ("windage", "T_WINDAGE"),
    ("windage_angle", "T_WINDAGE_ANGLE"),
    ("slant_distance", "T_SLANT_DISTANCE"),
    ("angle", "T_ANGLE"),
    ("velocity", "T_VELOCITY"),
    ("mach", "T_MACH"),
    ("energy", "T_ENERGY"),
    ("density_ratio", "T_DENSITY_RATIO"),
    ("drag", "T_DRAG"),
    ("flag", "T_FLAG"),
)


def row_dict(bc, t):
    d = {}
    for name, const in ROW_FIELDS:
        v = t[getattr(bc, const)]
        d[name] = int(v) if name == "flag" else float(v)
    return d


def run_case(bc, shot, case):
    """Run the operation of `case`; the result has the shape of case["expected"]."""
    op, p = case["op"], case["params"]
    if op == "integrate":
        req = bc.Request(
            range_limit_ft=p["max_range_m"] / FT,
            range_step_ft=p["step_m"] / FT,
            time_step=p["time_step_s"],
            filter_flags=p["flags"],
        )
        rows, _reason = bc.integrate(shot, req)
        return {"rows": [row_dict(bc, r) for r in rows]}
    if op == "find_apex":
        return {"row": row_dict(bc, bc.find_apex(shot))}
    if op == "find_max_range":
        lo, hi = p["angle_bracket_deg"]
        # the bracket is in DEGREES (tiny_bclibc_find_max_range(low_deg, high_deg)); the result angle is in radians
        dist, ang = bc.find_max_range(shot, lo, hi)
        return {"max_range": float(dist), "max_range_angle": float(ang)}
    if op == "zero_angle":
        return {"zero_angle": float(bc.find_zero_angle(shot, p["distance_m"] / FT))}
    if op == "zero_point":
        a, t = bc.zero_point(shot, p["distance_m"] / FT)
        return {"zero_angle": float(a), "row": row_dict(bc, t)}
    if op == "find_zero_angle":
        return {"zero_angle": float(bc.find_zero_angle_ridder(shot, p["distance_m"] / FT))}
    if op == "find_zero_point":
        a, t = bc.zero_point_ridder(shot, p["distance_m"] / FT)
        return {"zero_angle": float(a), "row": row_dict(bc, t)}
    if op == "integrate_raw_at":
        raw, t = bc.integrate_at(shot, getattr(bc, RAW_KEYS[p["key"]]), p["value"])
        # BaseTrajData as a tuple: (time, px, py, pz, vx, vy, vz, mach), raw ft, s, ft/s.  Since bclibc #65 its last field is
        # the SPEED OF SOUND in ft/s (the spec's BaseTrajData.mach, the fixture's raw.mach), like the full core: used as is.
        return {
            "raw": {
                "time": float(raw[0]),
                "position": [float(raw[1]), float(raw[2]), float(raw[3])],
                "velocity": [float(raw[4]), float(raw[5]), float(raw[6])],
                "mach": float(raw[7]),
            },
            "row": row_dict(bc, t),
        }
    raise AssertionError("unknown operation %r" % op)


# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Comparison (|a - e| <= abs + rel * |e|; flags and row counts exactly; NaN fails)
# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

_RAW_KINDS = {"time": "raw_time", "position": "raw_position", "velocity": "raw_velocity", "mach": "raw_mach"}


def compare(actual, expected, path, doc, tol, out):
    """Append (path, actual, expected, error, allowed) for every value outside its tolerance."""
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            out.append((path + " (fields)", sorted(actual), sorted(expected), math.inf, 0.0))
            return
        for key in expected:
            compare(actual[key], expected[key], path + "." + key, doc, tol, out)
        return
    if isinstance(expected, list):
        if len(actual) != len(expected):
            out.append((path + " (length)", len(actual), len(expected), math.inf, 0.0))
            return
        for i in range(len(expected)):
            compare(actual[i], expected[i], "%s[%d]" % (path, i), doc, tol, out)
        return
    parts = path.split(".")
    field = parts[-1].split("[")[0]
    if field == "flag":
        if actual != expected:
            out.append((path, actual, expected, math.inf, 0.0))
        return
    kind_key = field
    if "raw" in parts:
        kind_key = _RAW_KINDS[parts[parts.index("raw") + 1].split("[")[0]]
    t = tol[doc["field_kinds"][kind_key]]
    allowed = t["abs"] + t["rel"] * abs(expected)
    error = abs(actual - expected)
    if not (error <= allowed):  # also catches NaN
        out.append((path, actual, expected, error, allowed))


def selftest():
    """The comparator itself: |a-e| <= abs + rel*|e| (inclusive), NaN fails, flags and row counts are exact."""
    doc = {"field_kinds": {"time": "time", "flag": "time"}}
    tol = {"time": {"abs": 1e-3, "rel": 1e-2}}

    def bad(a, e):
        out = []
        compare(a, e, "", doc, tol, out)
        return len(out)

    assert bad({"time": 100.9}, {"time": 100.0}) == 0  # error 0.9 <= 0.001 + 1.0
    assert bad({"time": 101.1}, {"time": 100.0}) == 1  # error 1.1 >  1.001
    assert bad({"time": 98.9}, {"time": 100.0}) == 1 and bad({"time": 99.1}, {"time": 100.0}) == 0
    assert bad({"time": 0.0009}, {"time": 0.0}) == 0 and bad({"time": 0.0011}, {"time": 0.0}) == 1
    assert bad({"time": float("nan")}, {"time": 1.0}) == 1
    assert bad({"flag": 8}, {"flag": 16}) == 1 and bad({"flag": 8}, {"flag": 8}) == 0
    assert bad({"rows": [{"time": 1.0}]}, {"rows": [{"time": 1.0}, {"time": 2.0}]}) == 1
    assert bad({"rows": [{"time": 1.0}, {"time": 2.5}]}, {"rows": [{"time": 1.0}, {"time": 2.0}]}) == 1


def split_mismatches(case, bad, actual, sdoc):
    """The mismatches that no finding explains, and those each finding explains (its proof must hold)."""
    unexplained, explained = [], {}
    for item in bad:
        for fid, _reason, applies, covers, proof in FINDINGS:
            if applies(case) and covers(item[0]) and proof(actual, case, sdoc):
                explained.setdefault(fid, []).append(item)
                break
        else:
            unexplained.append(item)
    return unexplained, explained


def describe(case, bad):
    bad = sorted(bad, key=lambda b: -(b[3] / b[4] if b[4] else math.inf))
    lines = [
        "  %s: actual %r expected %r |err| %.3e > allowed %.3e" % (path or "<root>", a, e, err, allowed)
        for path, a, e, err, allowed in bad[:6]
    ]
    return "%s (%s tolerance, oracle %s): %d value(s) outside tolerance\n%s" % (
        case["id"],
        case["tolerance"],
        case["oracle"],
        len(bad),
        "\n".join(lines),
    )


# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Run
# ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────


def load_fixture():
    path = fixture_path()
    try:
        f = open(path)
    except OSError:
        return None, "%s does not exist (init the bclibc submodule, or set %s)" % (path, ENV_DIR)
    try:
        doc = json.loads(f.read())
    finally:
        f.close()
    if doc["meta"]["schema_version"] != SUPPORTED_SCHEMA:
        raise AssertionError(
            "convergence.json schema %r, this test reads %d" % (doc["meta"]["schema_version"], SUPPORTED_SCHEMA)
        )
    return doc, ""


def check_matrix(bc, doc):
    """The matrix is the contract: it must describe the fixture and the module as they are."""
    cases = doc["cases"]
    assert {c["method"] for c in cases} == set(METHODS), "fixture methods %r != matrix" % sorted({c["method"] for c in cases})
    assert {c["op"] for c in cases} == set(OPS), "fixture ops %r != matrix" % sorted({c["op"] for c in cases})
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "case ids are not unique"
    # supported ops exist in the module; an op marked unsupported must really be absent (so the matrix is updated the
    # day the wrapper grows it)
    for name in ("integrate", "integrate_at", "find_apex", "find_max_range", "find_zero_angle", "zero_point"):
        assert hasattr(bc, name), "module has no %s" % name
    for name in API_OPS:
        assert hasattr(bc, name), "module has no %s" % name
    public = {n for n in dir(bc) if not n.startswith("_") and callable(getattr(bc, n))}
    new = public - API_OPS - API_HELPERS
    assert not new, "module has new public callable(s) %s: put them in the support matrix (OPS / METHODS, run_case, API_OPS) or API_HELPERS" % sorted(new)
    for name in ("integrate_euler", "integrate_rk4", "integrate_verlet", "integrate_rkck", "integrate_dopri", "Method"):
        assert not hasattr(bc, name), "module now has %s: support another method in METHODS" % name
    for const in RAW_KEYS.values():
        assert hasattr(bc, const), "module has no %s" % const


def main():
    import tiny_bclibc as bc

    single = bc.version().endswith("-sp")
    strict = (not single) or (os.getenv("BCLIBC_CONVERGENCE_STRICT") or "") in ("1", "true", "yes")

    doc, why = load_fixture()
    if doc is None:
        print(("FAIL" if IN_CI else "SKIP") + ": convergence fixture missing: " + why)
        return 1 if IN_CI else 0
    selftest()
    check_matrix(bc, doc)

    shots = {}
    for s in doc["shots"]:
        shots[s["id"]] = s
    field_kinds = doc["field_kinds"]
    tolerances = doc["tolerances"]
    cases = doc["cases"]
    del doc["cases"]

    print("tiny_bclibc", bc.version(), "| python", sys.implementation.name, "| float is", end=" ")
    print("64-bit" if 1.0 + 1e-15 != 1.0 else "32-bit")
    print("fixture: bclibc", doc["meta"].get("bclibc_git_sha"), "py_ballisticcalc", doc["meta"].get("py_ballisticcalc_git_sha"))

    stats = {}  # method -> counters

    def count(method, what):
        st = stats.setdefault(method, {"passed": 0, "xfailed": 0, "skipped": 0, "failed": 0, "xpassed": 0})
        st[what] += 1

    skips = {}  # reason -> n
    failures = []
    shot_cache = {}
    sdoc = {"field_kinds": field_kinds, "tolerances": tolerances}

    for case in cases:
        method = case["method"]
        reason = case_skip_reason(case) or shot_skip_reason(shots[case["shot"]])
        if reason:
            count(method, "skipped")
            skips[reason] = skips.get(reason, 0) + 1
            continue
        sid = case["shot"]
        if sid not in shot_cache:
            shot_cache[sid] = build_shot(bc, shots[sid])
        try:
            actual = run_case(bc, shot_cache[sid], case)
            bad = []
            compare(actual, case["expected"], "", sdoc, tolerances[case["tolerance"]], bad)
        except Exception as e:  # an API error is a failure of the case, not of the run
            failures.append("%s: raised %s: %s" % (case["id"], type(e).__name__, e))
            count(method, "failed")
            continue
        unexplained, explained = split_mismatches(case, bad, actual, sdoc)
        findings_here = [f for f in FINDINGS if f[2](case)]
        if unexplained:
            failures.append(describe(case, unexplained))
            count(method, "failed")
        elif findings_here:
            # strict xfail: the finding must still be visible in this case
            if explained:
                count(method, "xfailed")
            else:
                failures.append("XPASS(strict) %s: finding %s no longer reproduces, remove it" % (case["id"], findings_here[0][0]))
                count(method, "xpassed")
        else:
            count(method, "passed")

    print()
    print("%-10s %7s %7s %7s %7s" % ("method", "passed", "xfailed", "skipped", "failed"))
    total_failed = 0
    for m in ("euler", "rk4", "verlet", "rkck", "dopri", "tsitouras"):
        st = stats.get(m, {})
        nfail = st.get("failed", 0) + st.get("xpassed", 0)
        total_failed += nfail
        print("%-10s %7d %7d %7d %7d" % (m, st.get("passed", 0), st.get("xfailed", 0), st.get("skipped", 0), nfail))
    print("skip reasons:")
    for r in sorted(skips):
        print("  %5d  %s" % (skips[r], r))
    for f in failures:
        print("FAIL", f)
    if failures and not strict:
        print(
            "=== INFORMATIONAL: %d case(s) outside tolerance on a single-precision build (%s); the gate is the "
            "double-precision FFI build, set BCLIBC_CONVERGENCE_STRICT=1 to gate this one ===" % (len(failures), bc.version())
        )
        return 0
    print("=== %s ===" % ("FAILED" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
