/**
 * bclibc_mp.c — MicroPython native module backed by tiny_bclibc (C99, header-only)
 *
 * Python API
 * ----------
 *   import bclibc
 *   from bclibc_types import Shot, Request, Wind, Config
 *
 *   bclibc.version()
 *   bclibc.integrate(shot._buf, shot._holder, req._buf)              -> (list[tuple], int)
 *   bclibc.integrate_stream(shot._buf, shot._holder, req._buf, cb)  -> (int total, int reason)
 *   bclibc.find_zero_angle(shot._buf, shot._holder, dist_ft)        -> float
 *   bclibc.zero_point(shot._buf, shot._holder, dist_ft)             -> (float, tuple)
 *   bclibc.find_zero_angle_ridder(shot._buf, shot._holder, dist_ft) -> float   (Ridder-only search, no Newton)
 *   bclibc.zero_point_ridder(shot._buf, shot._holder, dist_ft)      -> (float, tuple)
 *   bclibc.find_apex(shot._buf, shot._holder)                       -> tuple
 *   bclibc.find_max_range(shot._buf, shot._holder, lo, hi)          -> (float_ft, float_rad)
 *   bclibc.integrate_at(shot._buf, shot._holder, key, target)       -> (tuple_base, tuple_full)
 *   bclibc.build_multibc(drag_type, bc_points_buf, out_mach_buf, out_cd_buf) -> count
 *
 * All shot/request arguments are packed binary buffers produced by
 * bclibc_types.Shot.pack() / Request.pack() — no dict parsing.
 *
 * Shot buffer layout (little-endian, produced by struct '<17f6fiBBH'):
 *   [0-67]   17 × float32: bc, weight_grain, diameter_inch, length_inch,
 *                           muzzle_velocity_fps, sight_height_ft, twist_inch,
 *                           temp_c, pressure_hpa, altitude_ft, humidity,
 *                           look_angle_rad, barrel_elevation_rad,
 *                           barrel_azimuth_rad, cant_angle_rad,
 *                           latitude_deg, azimuth_deg
 *   [68-91]   6 × float32: cStepMultiplier, cZeroFindingAccuracy,
 *                           cMinimumVelocity, cMaximumDrop,
 *                           cGravityConstant, cMinimumAltitude
 *   [92-95]   int32:  cMaxIterations
 *   [96]      uint8:  drag_type (0=G1, 1=G7, 2=custom)
 *   [97]      uint8:  wind_count
 *   [98-99]   uint16: drag_count
 *   [100..]   wind_count × 16 bytes (4 × float32 each)
 *   [100 + wind_count*16 ..] drag_count × 8 bytes (2 × float32 each, custom only)
 *
 * Request buffer layout (struct '<3fi'):
 *   [0-11]  3 × float32: range_limit_ft, range_step_ft, time_step
 *   [12-15] int32: filter_flags
 */

#ifdef BCLIBC_BUILD_NATMOD
#include "py/dynruntime.h"
#undef mp_obj_new_float
#define mp_obj_new_float(d) mp_obj_new_float_from_d((double)(d))
#undef mp_obj_get_float
#define mp_obj_get_float(o) mp_obj_get_float_to_d(o)
/* dynruntime.h defines mp_raise_msg(type, const char*) — pass string directly */
#define _RAISE_BCLIBC_ERROR(msg) mp_raise_msg(&mp_type_ValueError, (msg))
#else
#include "py/obj.h"
#include "py/runtime.h"
#include "py/misc.h"
/* usermod: mp_raise_msg takes mp_rom_error_text_t; use varg with %s for runtime strings */
#define _RAISE_BCLIBC_ERROR(msg) mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%s"), (msg))
/* Explicit cast silences -Wdouble-promotion when real_t=float and mp_float_t=double (e.g. wasm_sp) */
#undef mp_obj_new_float
#define mp_obj_new_float(v) mp_obj_new_float_from_d((double)(v))
#endif

#include "tiny_bclibc.h"
#include "generated/bclibc_mp/version.h"

/* ── Error helpers ───────────────────────────────────────────────────────── */

static const char *_tiny_bclibc_err_str(int32_t rc)
{
    switch (rc)
    {
    case TINY_BCLIBC_ERR_RUNTIME:
        return "runtime error";
    case TINY_BCLIBC_ERR_OUT_OF_RANGE:
        return "trajectory out of range";
    case TINY_BCLIBC_ERR_ZERO_FINDING:
        return "zero finding failed";
    case TINY_BCLIBC_ERR_INTERCEPTION:
        return "interception error";
    case TINY_BCLIBC_ERR_INVALID_ARG:
        return "invalid argument";
    case TINY_BCLIBC_ERR_BUF_TOO_SMALL:
        return "buffer too small";
    default:
        return "unknown tiny_bclibc error";
    }
}

/* ── Constants ───────────────────────────────────────────────────────────── */

#define MAX_DRAG_PTS 200
#define MAX_WINDS 16
#define MAX_BC_POINTS 16

/* Shot buffer offsets (must match bclibc_types._SHOT_HDR layout) */
#define SHOT_HDR_SIZE 100u
#define OFF_CFG_MAXITER 92u /* int32_t */
#define OFF_DRAG_TYPE 96u   /* uint8_t */
#define OFF_WIND_CNT 97u    /* uint8_t */
#define OFF_DRAG_CNT 98u    /* uint16_t */
#define OFF_WINDS_START 100u

/* Request buffer offsets (struct '<3fi') */
#define REQ_SIZE 16u

/* ── Safe unaligned read/write helpers (byte-by-byte, no <string.h> needed) ── */

static float _rdf(const uint8_t *p, uint32_t off)
{
    union
    {
        uint32_t u;
        float f;
    } x;
    x.u = (uint32_t)p[off] | ((uint32_t)p[off + 1] << 8) | ((uint32_t)p[off + 2] << 16) | ((uint32_t)p[off + 3] << 24);
    return x.f;
}

static int32_t _rdi(const uint8_t *p, uint32_t off)
{
    return (int32_t)((uint32_t)p[off] | ((uint32_t)p[off + 1] << 8) | ((uint32_t)p[off + 2] << 16) | ((uint32_t)p[off + 3] << 24));
}

static uint16_t _rdu16(const uint8_t *p, uint32_t off)
{
    return (uint16_t)((uint32_t)p[off] | ((uint32_t)p[off + 1] << 8));
}

static void _wrf(uint8_t *p, uint32_t off, float v)
{
    union
    {
        uint32_t u;
        float f;
    } x;
    x.f = v;
    p[off] = (uint8_t)(x.u & 0xffu);
    p[off + 1] = (uint8_t)((x.u >> 8) & 0xffu);
    p[off + 2] = (uint8_t)((x.u >> 16) & 0xffu);
    p[off + 3] = (uint8_t)((x.u >> 24) & 0xffu);
}

#include "drag_tables.h"

/* ── Multi-BC drag curve builder ─────────────────────────────────────────── */

/* Linear interpolation of BC at a single Mach value; bc_mach[]/bc_val[] must
 * be sorted ascending by bc_mach. Clamps outside the point range (returns
 * the nearest endpoint's value), matching py-ballisticcalc's
 * linear_interpolation() boundary behavior.
 *
 * Kept `static` (not exported) despite the descriptive
 * `tiny_bclibc_mp_`-prefixed name: bcp_dispatch_mp.h reuses this exact
 * interpolate-against-a-reference-table math for LOAD_PROFILE's
 * *_MULTIBC handling (same as Epic 2's MultiBC()/build_multibc()), but
 * that header is `#include`d into this same translation unit (see its
 * own top comment for why), not compiled separately -- no `extern`
 * needed, just a function defined earlier in the same file. */
static real_t tiny_bclibc_mp_interp_bc(const real_t *bc_mach, const real_t *bc_val, int32_t n, real_t mach)
{
    if (mach <= bc_mach[0])
        return bc_val[0];
    if (mach >= bc_mach[n - 1])
        return bc_val[n - 1];
    int32_t lo = 0, hi = n - 1;
    while (hi - lo > 1)
    {
        int32_t mid = (lo + hi) / 2;
        if (bc_mach[mid] <= mach)
            lo = mid;
        else
            hi = mid;
    }
    real_t t = (mach - bc_mach[lo]) / (bc_mach[hi] - bc_mach[lo]);
    return bc_val[lo] + t * (bc_val[hi] - bc_val[lo]);
}

/* Insertion sort by mach ascending; n is small (<= MAX_BC_POINTS), so O(n^2)
 * is fine and this avoids pulling in qsort(). Kept `static` -- see
 * tiny_bclibc_mp_interp_bc()'s own comment just above. */
static void tiny_bclibc_mp_sort_bc_points(real_t *mach, real_t *val, int32_t n)
{
    for (int32_t i = 1; i < n; i++)
    {
        real_t m = mach[i], v = val[i];
        int32_t j = i - 1;
        while (j >= 0 && mach[j] > m)
        {
            mach[j + 1] = mach[j];
            val[j + 1] = val[j];
            j--;
        }
        mach[j + 1] = m;
        val[j + 1] = v;
    }
}

/* build_multibc(drag_type, bc_points_buf, out_mach_buf, out_cd_buf) -> count
 *
 * Folds multiple BC-at-Mach points into a single custom drag curve, the same
 * way py-ballisticcalc's DragModelMultiBC() does: for each point of the
 * chosen reference table (G1 or G7), divide its Cd by the BC ratio
 * interpolated from bc_points at that point's Mach value. The caller always
 * passes bc=1.0 into Shot() for the resulting curve — the constant cancels
 * out of drag_by_mach()'s Cd(mach)*K/bc algebraically, so no BC baseline
 * (sectional density or otherwise) needs to be threaded through here.
 *
 * bc_points_buf: bc_points_buf.len/8 points, each an interleaved
 *   (mach:float32, bc:float32) pair, any order (sorted internally).
 * out_mach_buf / out_cd_buf: caller-allocated write buffers, each at least
 *   MAX_DRAG_PTS*4 bytes (covers both G1_N and G7_N); filled with packed
 *   float32 values for exactly the returned count, tail left untouched.
 */
static mp_obj_t mp_bclibc_build_multibc(size_t n_args, const mp_obj_t *args)
{
    /* args: drag_type (0=G1, 1=G7), bc_points_buf, out_mach_buf, out_cd_buf */
    uint8_t drag_type = (uint8_t)mp_obj_get_int(args[0]);

    mp_buffer_info_t pbi, mbi, cbi;
    mp_get_buffer_raise(args[1], &pbi, MP_BUFFER_READ);
    mp_get_buffer_raise(args[2], &mbi, MP_BUFFER_WRITE);
    mp_get_buffer_raise(args[3], &cbi, MP_BUFFER_WRITE);

    int32_t n_pts = (int32_t)(pbi.len / 8u);
    if (n_pts < 1 || n_pts > MAX_BC_POINTS)
        _RAISE_BCLIBC_ERROR("invalid bc_points count");

    real_t bc_mach[MAX_BC_POINTS], bc_val[MAX_BC_POINTS];
    const uint8_t *pp = (const uint8_t *)pbi.buf;
    for (int32_t i = 0; i < n_pts; i++)
    {
        bc_mach[i] = (real_t)_rdf(pp, (uint32_t)i * 8u);
        bc_val[i] = (real_t)_rdf(pp, (uint32_t)i * 8u + 4u);
    }
    tiny_bclibc_mp_sort_bc_points(bc_mach, bc_val, n_pts);

    const real_t *ref_mach = (drag_type == 0u) ? g1_mach : g7_mach;
    const real_t *ref_cd = (drag_type == 0u) ? g1_cd : g7_cd;
    int32_t ref_n = (drag_type == 0u) ? G1_N : G7_N;

    if ((uint32_t)mbi.len < (uint32_t)ref_n * 4u || (uint32_t)cbi.len < (uint32_t)ref_n * 4u)
        _RAISE_BCLIBC_ERROR("output buffer too small");

    uint8_t *mo = (uint8_t *)mbi.buf;
    uint8_t *co = (uint8_t *)cbi.buf;
    for (int32_t i = 0; i < ref_n; i++)
    {
        real_t bc_at = tiny_bclibc_mp_interp_bc(bc_mach, bc_val, n_pts, ref_mach[i]);
        _wrf(mo, (uint32_t)i * 4u, (float)ref_mach[i]);
        _wrf(co, (uint32_t)i * 4u, (float)(ref_cd[i] / bc_at));
    }
    return mp_obj_new_int(ref_n);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mp_bclibc_build_multibc_obj, 4, 4, mp_bclibc_build_multibc);

/* ── Tuple converters ────────────────────────────────────────────────────── */

static mp_obj_t traj_to_tuple(const TINY_BCLIBC_TrajectoryData *r)
{
    mp_obj_t items[16];
    items[0] = mp_obj_new_float(r->time);
    items[1] = mp_obj_new_float(r->distance_ft);
    items[2] = mp_obj_new_float(r->velocity_fps);
    items[3] = mp_obj_new_float(r->mach);
    items[4] = mp_obj_new_float(r->height_ft);
    items[5] = mp_obj_new_float(r->slant_height_ft);
    items[6] = mp_obj_new_float(r->drop_angle_rad);
    items[7] = mp_obj_new_float(r->windage_ft);
    items[8] = mp_obj_new_float(r->windage_angle_rad);
    items[9] = mp_obj_new_float(r->slant_distance_ft);
    items[10] = mp_obj_new_float(r->angle_rad);
    items[11] = mp_obj_new_float(r->density_ratio);
    items[12] = mp_obj_new_float(r->drag);
    items[13] = mp_obj_new_float(r->energy_ft_lb);
    items[14] = mp_obj_new_float(r->ogw_lb);
    items[15] = mp_obj_new_int((mp_int_t)r->flag);
    return mp_obj_new_tuple(16, items);
}

static mp_obj_t base_traj_to_tuple(const TINY_BCLIBC_BaseTrajData *r)
{
    mp_obj_t items[8];
    items[0] = mp_obj_new_float(r->time);
    items[1] = mp_obj_new_float(r->px);
    items[2] = mp_obj_new_float(r->py);
    items[3] = mp_obj_new_float(r->pz);
    items[4] = mp_obj_new_float(r->vx);
    items[5] = mp_obj_new_float(r->vy);
    items[6] = mp_obj_new_float(r->vz);
    items[7] = mp_obj_new_float(r->mach);
    return mp_obj_new_tuple(8, items);
}

/* ── ShotHolder (Python-owned, pre-allocated per Shot instance) ──────────── */

typedef struct
{
    TINY_BCLIBC_Shot shot;
    real_t mach_data[MAX_DRAG_PTS]; /* custom drag only */
    real_t cd_data[MAX_DRAG_PTS];   /* custom drag only */
#ifndef TINY_BCLIBC_SINGLE_PRECISION
    TINY_BCLIBC_Wind winds[MAX_WINDS]; /* double build: convert float32 → double */
#endif
    TINY_BCLIBC_CurvePoint curve_buf[MAX_DRAG_PTS];
} ShotHolder;

/* ── Buffer → ShotProps ─────────────────────────────────────────────────── */

static int32_t build_props_buf(mp_obj_t shot_obj, mp_obj_t holder_obj, TINY_BCLIBC_ShotProps *out)
{
    mp_buffer_info_t bi, hi;
    mp_get_buffer_raise(shot_obj, &bi, MP_BUFFER_READ);
    mp_get_buffer_raise(holder_obj, &hi, MP_BUFFER_WRITE);
    if (bi.len < SHOT_HDR_SIZE || hi.len < sizeof(ShotHolder))
        return TINY_BCLIBC_ERR_INVALID_ARG;

    const uint8_t *p = (const uint8_t *)bi.buf;
    ShotHolder *h = (ShotHolder *)hi.buf;
    TINY_BCLIBC_Shot *s = &h->shot;

    /* 17 scalar floats at offsets 0, 4, 8, ... 64 */
    s->bc = (real_t)_rdf(p, 0);
    s->weight_grain = (real_t)_rdf(p, 4);
    s->diameter_inch = (real_t)_rdf(p, 8);
    s->length_inch = (real_t)_rdf(p, 12);
    s->muzzle_velocity_fps = (real_t)_rdf(p, 16);
    s->sight_height_ft = (real_t)_rdf(p, 20);
    s->twist_inch = (real_t)_rdf(p, 24);
    s->temp_c = (real_t)_rdf(p, 28);
    s->pressure_hpa = (real_t)_rdf(p, 32);
    s->altitude_ft = (real_t)_rdf(p, 36);
    s->humidity = (real_t)_rdf(p, 40);
    s->look_angle_rad = (real_t)_rdf(p, 44);
    s->barrel_elevation_rad = (real_t)_rdf(p, 48);
    s->barrel_azimuth_rad = (real_t)_rdf(p, 52);
    s->cant_angle_rad = (real_t)_rdf(p, 56);
    s->latitude_deg = (real_t)_rdf(p, 60);
    s->azimuth_deg = (real_t)_rdf(p, 64);

    /* 6 config floats at offsets 68..88 (Python order), cMaxIterations int32 at 92 */
    s->config.cStepMultiplier = (real_t)_rdf(p, 68);
    s->config.cZeroFindingAccuracy = (real_t)_rdf(p, 72);
    s->config.cMinimumVelocity = (real_t)_rdf(p, 76);
    s->config.cMaximumDrop = (real_t)_rdf(p, 80);
    s->config.cGravityConstant = (real_t)_rdf(p, 84);
    s->config.cMinimumAltitude = (real_t)_rdf(p, 88);
    s->config.cMaxIterations = _rdi(p, OFF_CFG_MAXITER);

    /* drag_type(96), wind_count(97), drag_count(98-99) */
    uint8_t drag_type = p[OFF_DRAG_TYPE];
    uint8_t wind_count = p[OFF_WIND_CNT];
    uint16_t drag_count = _rdu16(p, OFF_DRAG_CNT);

    uint32_t winds_off = OFF_WINDS_START;
    uint32_t drag_off = winds_off + (uint32_t)wind_count * 16u;

    /* validate total buffer length */
    {
        uint32_t needed = drag_off;
        if (drag_type == 2u)
            needed += (uint32_t)drag_count * 8u;
        if ((uint32_t)bi.len < needed)
            return TINY_BCLIBC_ERR_INVALID_ARG;
    }

    /* drag table */
    if (drag_type == 0u)
    { /* G1 — static table, zero-copy */
        s->mach_data = g1_mach;
        s->cd_data = g1_cd;
        s->drag_table_size = G1_N;
    }
    else if (drag_type == 2u)
    { /* custom — de-interleave {mach,cd} pairs into holder arrays */
        int32_t n = (int32_t)drag_count;
        if (n > MAX_DRAG_PTS)
            n = MAX_DRAG_PTS;
        for (int32_t i = 0; i < n; i++)
        {
            uint32_t off = drag_off + (uint32_t)i * 8u;
            h->mach_data[i] = (real_t)_rdf(p, off);
            h->cd_data[i] = (real_t)_rdf(p, off + 4u);
        }
        s->mach_data = h->mach_data;
        s->cd_data = h->cd_data;
        s->drag_table_size = n;
    }
    else
    { /* G7 — static table, zero-copy */
        s->mach_data = g7_mach;
        s->cd_data = g7_cd;
        s->drag_table_size = G7_N;
    }

    /* winds */
    int32_t wn = (int32_t)wind_count;
    if (wn > MAX_WINDS)
        wn = MAX_WINDS;
#ifdef TINY_BCLIBC_SINGLE_PRECISION
    /* sp build: TINY_BCLIBC_Wind = {float×4} matches Python buffer layout exactly */
    s->winds = (const TINY_BCLIBC_Wind *)(p + winds_off);
#else
    /* dp build: convert float32 → double per field */
    for (int32_t i = 0; i < wn; i++)
    {
        uint32_t off = winds_off + (uint32_t)i * 16u;
        h->winds[i].velocity_fps = (real_t)_rdf(p, off);
        h->winds[i].direction_from_rad = (real_t)_rdf(p, off + 4u);
        h->winds[i].until_distance_ft = (real_t)_rdf(p, off + 8u);
        h->winds[i].max_distance_ft = (real_t)_rdf(p, off + 12u);
    }
    s->winds = h->winds;
#endif
    s->wind_count = wn;

    return tiny_bclibc_build_shot_props(s, h->curve_buf, out);
}

/* ── Request buffer parser ──────────────────────────────────────────────── */

static void parse_req(mp_obj_t req_obj, TINY_BCLIBC_TrajectoryRequest *req)
{
    mp_buffer_info_t bi;
    mp_get_buffer_raise(req_obj, &bi, MP_BUFFER_READ);
    const uint8_t *p = (const uint8_t *)bi.buf;
    req->range_limit_ft = (real_t)_rdf(p, 0);
    req->range_step_ft = (real_t)_rdf(p, 4);
    req->time_step = (real_t)_rdf(p, 8);
    req->filter_flags = _rdi(p, 12);
}

/* ── Module functions ────────────────────────────────────────────────────── */

static mp_obj_t mp_bclibc_version(void)
{
#ifdef TINY_BCLIBC_SINGLE_PRECISION
    static const char _v[] = MP_BCLIBC_VERSION "-sp";
#else
    static const char _v[] = MP_BCLIBC_VERSION "-dp";
#endif
    return mp_obj_new_str(_v, sizeof(_v) - 1);
}
static MP_DEFINE_CONST_FUN_OBJ_0(mp_bclibc_version_obj, mp_bclibc_version);

static mp_obj_t mp_bclibc_find_zero_angle(mp_obj_t shot_arg, mp_obj_t holder_arg, mp_obj_t dist_arg)
{
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(shot_arg, holder_arg, &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    real_t angle = REAL_C(0.0);
    rc = tiny_bclibc_find_zero_angle(&props, (real_t)mp_obj_get_float(dist_arg), &angle);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    return mp_obj_new_float(angle);
}
static MP_DEFINE_CONST_FUN_OBJ_3(mp_bclibc_find_zero_angle_obj, mp_bclibc_find_zero_angle);

static mp_obj_t mp_bclibc_zero_point(mp_obj_t shot_arg, mp_obj_t holder_arg, mp_obj_t dist_arg)
{
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(shot_arg, holder_arg, &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    TINY_BCLIBC_ZeroPointResult out;
    rc = tiny_bclibc_find_zero_point(&props, (real_t)mp_obj_get_float(dist_arg), &out);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    /* `out.point` is the terminal point retained by the winning zero-solver
     * iteration; do not call integrate_at() here or in a wrapper. */
    mp_obj_t items[2] = {mp_obj_new_float(out.angle_rad), traj_to_tuple(&out.point)};
    return mp_obj_new_tuple(2, items);
}
static MP_DEFINE_CONST_FUN_OBJ_3(mp_bclibc_zero_point_obj, mp_bclibc_zero_point);

static mp_obj_t mp_bclibc_find_zero_angle_ridder(mp_obj_t shot_arg, mp_obj_t holder_arg, mp_obj_t dist_arg)
{
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(shot_arg, holder_arg, &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    real_t angle = REAL_C(0.0);
    rc = tiny_bclibc_find_zero_angle_ridder(&props, (real_t)mp_obj_get_float(dist_arg), &angle);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    return mp_obj_new_float(angle);
}
static MP_DEFINE_CONST_FUN_OBJ_3(mp_bclibc_find_zero_angle_ridder_obj, mp_bclibc_find_zero_angle_ridder);

static mp_obj_t mp_bclibc_zero_point_ridder(mp_obj_t shot_arg, mp_obj_t holder_arg, mp_obj_t dist_arg)
{
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(shot_arg, holder_arg, &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    TINY_BCLIBC_ZeroPointResult out;
    rc = tiny_bclibc_find_zero_point_ridder(&props, (real_t)mp_obj_get_float(dist_arg), &out);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    mp_obj_t items[2] = {mp_obj_new_float(out.angle_rad), traj_to_tuple(&out.point)};
    return mp_obj_new_tuple(2, items);
}
static MP_DEFINE_CONST_FUN_OBJ_3(mp_bclibc_zero_point_ridder_obj, mp_bclibc_zero_point_ridder);

static mp_obj_t mp_bclibc_find_apex(mp_obj_t shot_arg, mp_obj_t holder_arg)
{
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(shot_arg, holder_arg, &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    TINY_BCLIBC_TrajectoryData out;
    rc = tiny_bclibc_find_apex(&props, &out);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    return traj_to_tuple(&out);
}
static MP_DEFINE_CONST_FUN_OBJ_2(mp_bclibc_find_apex_obj, mp_bclibc_find_apex);

static mp_obj_t mp_bclibc_find_max_range(size_t n_args, const mp_obj_t *args)
{
    /* args: shot, holder, lo, hi */
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(args[0], args[1], &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    real_t out_range = REAL_C(0.0), out_angle = REAL_C(0.0);
    rc = tiny_bclibc_find_max_range(&props,
                                    (real_t)mp_obj_get_float(args[2]),
                                    (real_t)mp_obj_get_float(args[3]),
                                    &out_range, &out_angle);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    mp_obj_t items[2] = {
        mp_obj_new_float(out_range),
        mp_obj_new_float(out_angle),
    };
    return mp_obj_new_tuple(2, items);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mp_bclibc_find_max_range_obj, 4, 4, mp_bclibc_find_max_range);

static mp_obj_t mp_bclibc_integrate(size_t n_args, const mp_obj_t *args)
{
    /* args: shot, holder, req, traj_buf */
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(args[0], args[1], &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));

    TINY_BCLIBC_TrajectoryRequest req;
    parse_req(args[2], &req);

    mp_buffer_info_t tbi;
    mp_get_buffer_raise(args[3], &tbi, MP_BUFFER_WRITE);
    TINY_BCLIBC_TrajectoryData *buf = (TINY_BCLIBC_TrajectoryData *)tbi.buf;
    int32_t cap = (int32_t)(tbi.len / sizeof(TINY_BCLIBC_TrajectoryData));

    int32_t written = 0, total = 0, reason = 0;
    rc = tiny_bclibc_integrate(&props, &req, buf, cap, &written, &total, &reason);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));

    mp_obj_t list = mp_obj_new_list(0, NULL);
    for (int32_t i = 0; i < written; i++)
        mp_obj_list_append(list, traj_to_tuple(&buf[i]));

    mp_obj_t result[2] = {list, mp_obj_new_int((mp_int_t)reason)};
    return mp_obj_new_tuple(2, result);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mp_bclibc_integrate_obj, 4, 4, mp_bclibc_integrate);

/* ── integrate_stream ────────────────────────────────────────────────────── */

typedef struct
{
    mp_obj_t callable;
} StreamCbCtx;

static int32_t mp_stream_cb(const TINY_BCLIBC_TrajectoryData *pt, void *ctx_)
{
    StreamCbCtx *ctx = (StreamCbCtx *)ctx_;
    mp_obj_t tup = traj_to_tuple(pt);
    mp_obj_t ret = mp_call_function_n_kw(ctx->callable, 1, 0, &tup);
    return mp_obj_is_true(ret) ? TINY_BCLIBC_TERM_HANDLER_STOP : 0;
}

static mp_obj_t mp_bclibc_integrate_stream(size_t n_args, const mp_obj_t *args)
{
    /* args: shot, holder, req, cb */
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(args[0], args[1], &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));

    TINY_BCLIBC_TrajectoryRequest req;
    parse_req(args[2], &req);

    StreamCbCtx cb_ctx = {args[3]};
    int32_t total = 0, reason = 0;
    rc = tiny_bclibc_integrate_stream(&props, &req, mp_stream_cb, &cb_ctx, &total, &reason, NULL);

    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));

    mp_obj_t result[2] = {mp_obj_new_int(total), mp_obj_new_int(reason)};
    return mp_obj_new_tuple(2, result);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mp_bclibc_integrate_stream_obj, 4, 4, mp_bclibc_integrate_stream);

static mp_obj_t mp_bclibc_integrate_at(size_t n_args, const mp_obj_t *args)
{
    /* args: shot, holder, key, target */
    TINY_BCLIBC_ShotProps props;
    int32_t rc = build_props_buf(args[0], args[1], &props);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    TINY_BCLIBC_BaseTrajData raw;
    TINY_BCLIBC_TrajectoryData full;
    rc = tiny_bclibc_integrate_at(&props,
                                  (int32_t)mp_obj_get_int(args[2]),
                                  (real_t)mp_obj_get_float(args[3]),
                                  &raw, &full);
    if (rc != TINY_BCLIBC_OK)
        _RAISE_BCLIBC_ERROR(_tiny_bclibc_err_str(rc));
    mp_obj_t result[2] = {base_traj_to_tuple(&raw), traj_to_tuple(&full)};
    return mp_obj_new_tuple(2, result);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mp_bclibc_integrate_at_obj, 4, 4, mp_bclibc_integrate_at);

/* bench() support -- see bench_mp.h's own top comment for why this is a
 * `.h` #include rather than inlined here or compiled separately. */
#include "bench_mp.h"

/* ── Module entry point ──────────────────────────────────────────────────── */

#ifdef BCLIBC_BUILD_NATMOD

mp_obj_t mpy_init(mp_obj_fun_bc_t *self, size_t n_args, size_t n_kw, mp_obj_t *args)
{
    MP_DYNRUNTIME_INIT_ENTRY

    mp_store_global(MP_QSTR_SHOT_HOLDER_SIZE, MP_OBJ_NEW_SMALL_INT((mp_int_t)sizeof(ShotHolder)));
    mp_store_global(MP_QSTR_TRAJ_DATA_SIZE, MP_OBJ_NEW_SMALL_INT((mp_int_t)sizeof(TINY_BCLIBC_TrajectoryData)));
    mp_store_global(MP_QSTR_version, MP_OBJ_FROM_PTR(&mp_bclibc_version_obj));
    mp_store_global(MP_QSTR_integrate, MP_OBJ_FROM_PTR(&mp_bclibc_integrate_obj));
    mp_store_global(MP_QSTR_integrate_stream, MP_OBJ_FROM_PTR(&mp_bclibc_integrate_stream_obj));
    mp_store_global(MP_QSTR_find_zero_angle, MP_OBJ_FROM_PTR(&mp_bclibc_find_zero_angle_obj));
    mp_store_global(MP_QSTR_zero_point, MP_OBJ_FROM_PTR(&mp_bclibc_zero_point_obj));
    mp_store_global(MP_QSTR_find_zero_angle_ridder, MP_OBJ_FROM_PTR(&mp_bclibc_find_zero_angle_ridder_obj));
    mp_store_global(MP_QSTR_zero_point_ridder, MP_OBJ_FROM_PTR(&mp_bclibc_zero_point_ridder_obj));
    mp_store_global(MP_QSTR_find_apex, MP_OBJ_FROM_PTR(&mp_bclibc_find_apex_obj));
    mp_store_global(MP_QSTR_find_max_range, MP_OBJ_FROM_PTR(&mp_bclibc_find_max_range_obj));
    mp_store_global(MP_QSTR_integrate_at, MP_OBJ_FROM_PTR(&mp_bclibc_integrate_at_obj));
    mp_store_global(MP_QSTR_build_multibc, MP_OBJ_FROM_PTR(&mp_bclibc_build_multibc_obj));
    mp_store_global(MP_QSTR_bench_lat_dp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_lat_dp_obj));
    mp_store_global(MP_QSTR_bench_lat_sp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_lat_sp_obj));
    mp_store_global(MP_QSTR_bench_thr_dp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_thr_dp_obj));
    mp_store_global(MP_QSTR_bench_thr_sp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_thr_sp_obj));
    mp_store_global(MP_QSTR_bench_peak_dp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_peak_dp_obj));
    mp_store_global(MP_QSTR_bench_peak_sp, MP_OBJ_FROM_PTR(&mp_bclibc_bench_peak_sp_obj));

    /* Trajectory flag constants */
    mp_store_global(MP_QSTR_TRAJ_FLAG_NONE, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_NONE));
    mp_store_global(MP_QSTR_TRAJ_FLAG_ZERO_UP, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO_UP));
    mp_store_global(MP_QSTR_TRAJ_FLAG_ZERO_DOWN, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO_DOWN));
    mp_store_global(MP_QSTR_TRAJ_FLAG_ZERO, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO));
    mp_store_global(MP_QSTR_TRAJ_FLAG_MACH, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_MACH));
    mp_store_global(MP_QSTR_TRAJ_FLAG_RANGE, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_RANGE));
    mp_store_global(MP_QSTR_TRAJ_FLAG_APEX, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_APEX));
    mp_store_global(MP_QSTR_TRAJ_FLAG_ALL, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_ALL));
    mp_store_global(MP_QSTR_TRAJ_FLAG_MRT, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_TRAJ_FLAG_MRT));

    /* Interpolation key constants */
    mp_store_global(MP_QSTR_INTERP_TIME, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_TIME));
    mp_store_global(MP_QSTR_INTERP_MACH, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_MACH));
    mp_store_global(MP_QSTR_INTERP_POS_X, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_POS_X));
    mp_store_global(MP_QSTR_INTERP_POS_Y, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_POS_Y));
    mp_store_global(MP_QSTR_INTERP_POS_Z, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_POS_Z));
    mp_store_global(MP_QSTR_INTERP_VEL_X, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_VEL_X));
    mp_store_global(MP_QSTR_INTERP_VEL_Y, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_VEL_Y));
    mp_store_global(MP_QSTR_INTERP_VEL_Z, MP_OBJ_NEW_SMALL_INT(TINY_BCLIBC_KEY_VEL_Z));

    /* Trajectory tuple field indices */
    mp_store_global(MP_QSTR_T_TIME, MP_OBJ_NEW_SMALL_INT(0));
    mp_store_global(MP_QSTR_T_DISTANCE, MP_OBJ_NEW_SMALL_INT(1));
    mp_store_global(MP_QSTR_T_VELOCITY, MP_OBJ_NEW_SMALL_INT(2));
    mp_store_global(MP_QSTR_T_MACH, MP_OBJ_NEW_SMALL_INT(3));
    mp_store_global(MP_QSTR_T_HEIGHT, MP_OBJ_NEW_SMALL_INT(4));
    mp_store_global(MP_QSTR_T_SLANT_HEIGHT, MP_OBJ_NEW_SMALL_INT(5));
    mp_store_global(MP_QSTR_T_DROP_ANGLE, MP_OBJ_NEW_SMALL_INT(6));
    mp_store_global(MP_QSTR_T_WINDAGE, MP_OBJ_NEW_SMALL_INT(7));
    mp_store_global(MP_QSTR_T_WINDAGE_ANGLE, MP_OBJ_NEW_SMALL_INT(8));
    mp_store_global(MP_QSTR_T_SLANT_DISTANCE, MP_OBJ_NEW_SMALL_INT(9));
    mp_store_global(MP_QSTR_T_ANGLE, MP_OBJ_NEW_SMALL_INT(10));
    mp_store_global(MP_QSTR_T_DENSITY_RATIO, MP_OBJ_NEW_SMALL_INT(11));
    mp_store_global(MP_QSTR_T_DRAG, MP_OBJ_NEW_SMALL_INT(12));
    mp_store_global(MP_QSTR_T_ENERGY, MP_OBJ_NEW_SMALL_INT(13));
    mp_store_global(MP_QSTR_T_OGW, MP_OBJ_NEW_SMALL_INT(14));
    mp_store_global(MP_QSTR_T_FLAG, MP_OBJ_NEW_SMALL_INT(15));

    MP_DYNRUNTIME_INIT_EXIT
}

#else /* usermod — static ROM dict registered via MP_REGISTER_MODULE */

/* ── BCP: co-processor wire codec/dispatch (BCLIBC_BCP=1 only) ────────────
 * `#include`d here, not compiled/registered as their own separate usermod
 * source files or Python modules -- everything BCP adds lives in this
 * same `_tiny_bclibc` native module (bclibc_module_globals_table below),
 * behind #ifdef BCLIBC_BCP, exactly like the existing `BCP` marker just
 * below. `_tiny_bclibc` (native) + `tiny_bclibc.py` (thin Python wrapper)
 * is this project's one established pattern for exposing C to Python;
 * BCP doesn't get a second one (`_bcp` or similar) just because its code
 * happens to live in separate source files -- bcp_frame_mp.h/
 * bcp_dispatch_mp.h are `#include`d for the same reason as before (see
 * bcp_frame_mp.h's own top comment: keeps their internal helpers
 * `static`, one line here instead of touching usermod/micropython.mk +
 * .cmake for every new BCP source file). Order matters: bcp_dispatch_mp.h
 * uses bcp_frame_mp.h's BCP_STATUS_* enum and reuses
 * tiny_bclibc_mp_interp_bc()/tiny_bclibc_mp_sort_bc_points() defined
 * earlier in this same file (both `static`, already in scope here).
 * BCLIBC_BCP can never reach a natmod build (only usermod/
 * micropython.mk/.cmake define it), so this is inert there regardless of
 * already being inside the usermod-only branch. */
#ifdef BCLIBC_BCP
#include "bcp/bcp_frame_mp.h"
#include "bcp/bcp_dispatch_mp.h"
#endif

static const mp_rom_map_elem_t bclibc_module_globals_table[] = {
    {MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR__tiny_bclibc)},
    /* size constants */
    {MP_ROM_QSTR(MP_QSTR_SHOT_HOLDER_SIZE), MP_ROM_INT(sizeof(ShotHolder))},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_DATA_SIZE), MP_ROM_INT(sizeof(TINY_BCLIBC_TrajectoryData))},
#ifdef BCLIBC_BCP
    /* coprocessor build marker -- BCLIBC_BCP=1 build, see usermod/manifest.py;
     * absent from plain usermod and natmod builds */
    {MP_ROM_QSTR(MP_QSTR_BCP), MP_ROM_TRUE},
    /* bcp_frame_mp.h -- wire framing (PROTOCOL.md §1-§2) */
    {MP_ROM_QSTR(MP_QSTR_crc16), MP_ROM_PTR(&mp_bcp_crc16_obj)},
    {MP_ROM_QSTR(MP_QSTR_cobs_encode), MP_ROM_PTR(&mp_bcp_cobs_encode_obj)},
    {MP_ROM_QSTR(MP_QSTR_cobs_decode), MP_ROM_PTR(&mp_bcp_cobs_decode_obj)},
    {MP_ROM_QSTR(MP_QSTR_build_frame), MP_ROM_PTR(&mp_bcp_build_frame_obj)},
    {MP_ROM_QSTR(MP_QSTR_parse_frame), MP_ROM_PTR(&mp_bcp_parse_frame_obj)},
    {MP_ROM_QSTR(MP_QSTR_drop_count), MP_ROM_PTR(&mp_bcp_drop_count_obj)},
    {MP_ROM_QSTR(MP_QSTR_HEADER_SIZE), MP_ROM_INT(BCP_HEADER_SIZE)},
    {MP_ROM_QSTR(MP_QSTR_CRC_SIZE), MP_ROM_INT(BCP_CRC_SIZE)},
    {MP_ROM_QSTR(MP_QSTR_MIN_PACKET_SIZE), MP_ROM_INT(BCP_MIN_PACKET_SIZE)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_OK), MP_ROM_INT(BCP_STATUS_OK)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_MORE), MP_ROM_INT(BCP_STATUS_MORE)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_INTERRUPTED), MP_ROM_INT(BCP_STATUS_INTERRUPTED)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_ERR_BAD_SIZE), MP_ROM_INT(BCP_STATUS_ERR_BAD_SIZE)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_ERR_BAD_ARG), MP_ROM_INT(BCP_STATUS_ERR_BAD_ARG)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_ERR_NOT_LOADED), MP_ROM_INT(BCP_STATUS_ERR_NOT_LOADED)},
    {MP_ROM_QSTR(MP_QSTR_STATUS_ERR_INTERNAL), MP_ROM_INT(BCP_STATUS_ERR_INTERNAL)},
    /* bcp_dispatch_mp.h -- command dispatch (PROTOCOL.md §4) */
    {MP_ROM_QSTR(MP_QSTR_dispatch), MP_ROM_PTR(&mp_bcp_dispatch_obj)},
    {MP_ROM_QSTR(MP_QSTR_run), MP_ROM_PTR(&mp_bcp_run_obj)},
    {MP_ROM_QSTR(MP_QSTR_CMD_LOAD_PROFILE), MP_ROM_INT(BCP_CMD_LOAD_PROFILE)},
    {MP_ROM_QSTR(MP_QSTR_CMD_LOAD_CONFIG), MP_ROM_INT(BCP_CMD_LOAD_CONFIG)},
    {MP_ROM_QSTR(MP_QSTR_CMD_LOAD_CONDITIONS), MP_ROM_INT(BCP_CMD_LOAD_CONDITIONS)},
    {MP_ROM_QSTR(MP_QSTR_CMD_INTEGRATE), MP_ROM_INT(BCP_CMD_INTEGRATE)},
    {MP_ROM_QSTR(MP_QSTR_CMD_INTEGRATE_FAST), MP_ROM_INT(BCP_CMD_INTEGRATE_FAST)},
    {MP_ROM_QSTR(MP_QSTR_CMD_INTEGRATE_AT), MP_ROM_INT(BCP_CMD_INTEGRATE_AT)},
    {MP_ROM_QSTR(MP_QSTR_CMD_RESET), MP_ROM_INT(BCP_CMD_RESET)},
    {MP_ROM_QSTR(MP_QSTR_CMD_IDENT), MP_ROM_INT(BCP_CMD_IDENT)},
    {MP_ROM_QSTR(MP_QSTR_CMD_ABORT), MP_ROM_INT(BCP_CMD_ABORT)},
    {MP_ROM_QSTR(MP_QSTR_MAX_WINDS), MP_ROM_INT(BCP_MAX_WINDS)},
    {MP_ROM_QSTR(MP_QSTR_MAX_DRAG_PTS), MP_ROM_INT(BCP_MAX_DRAG_PTS)},
    {MP_ROM_QSTR(MP_QSTR_MAX_BC_POINTS), MP_ROM_INT(BCP_MAX_BC_POINTS)},
#endif
    /* functions */
    {MP_ROM_QSTR(MP_QSTR_version), MP_ROM_PTR(&mp_bclibc_version_obj)},
    {MP_ROM_QSTR(MP_QSTR_integrate), MP_ROM_PTR(&mp_bclibc_integrate_obj)},
    {MP_ROM_QSTR(MP_QSTR_integrate_stream), MP_ROM_PTR(&mp_bclibc_integrate_stream_obj)},
    {MP_ROM_QSTR(MP_QSTR_find_zero_angle), MP_ROM_PTR(&mp_bclibc_find_zero_angle_obj)},
    {MP_ROM_QSTR(MP_QSTR_zero_point), MP_ROM_PTR(&mp_bclibc_zero_point_obj)},
    {MP_ROM_QSTR(MP_QSTR_find_zero_angle_ridder), MP_ROM_PTR(&mp_bclibc_find_zero_angle_ridder_obj)},
    {MP_ROM_QSTR(MP_QSTR_zero_point_ridder), MP_ROM_PTR(&mp_bclibc_zero_point_ridder_obj)},
    {MP_ROM_QSTR(MP_QSTR_find_apex), MP_ROM_PTR(&mp_bclibc_find_apex_obj)},
    {MP_ROM_QSTR(MP_QSTR_find_max_range), MP_ROM_PTR(&mp_bclibc_find_max_range_obj)},
    {MP_ROM_QSTR(MP_QSTR_integrate_at), MP_ROM_PTR(&mp_bclibc_integrate_at_obj)},
    {MP_ROM_QSTR(MP_QSTR_build_multibc), MP_ROM_PTR(&mp_bclibc_build_multibc_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_lat_dp), MP_ROM_PTR(&mp_bclibc_bench_lat_dp_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_lat_sp), MP_ROM_PTR(&mp_bclibc_bench_lat_sp_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_thr_dp), MP_ROM_PTR(&mp_bclibc_bench_thr_dp_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_thr_sp), MP_ROM_PTR(&mp_bclibc_bench_thr_sp_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_peak_dp), MP_ROM_PTR(&mp_bclibc_bench_peak_dp_obj)},
    {MP_ROM_QSTR(MP_QSTR_bench_peak_sp), MP_ROM_PTR(&mp_bclibc_bench_peak_sp_obj)},
    /* trajectory flags */
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_NONE), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_NONE)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_ZERO_UP), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO_UP)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_ZERO_DOWN), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO_DOWN)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_ZERO), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_ZERO)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_MACH), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_MACH)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_RANGE), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_RANGE)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_APEX), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_APEX)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_ALL), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_ALL)},
    {MP_ROM_QSTR(MP_QSTR_TRAJ_FLAG_MRT), MP_ROM_INT(TINY_BCLIBC_TRAJ_FLAG_MRT)},
    /* interpolation keys */
    {MP_ROM_QSTR(MP_QSTR_INTERP_TIME), MP_ROM_INT(TINY_BCLIBC_KEY_TIME)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_MACH), MP_ROM_INT(TINY_BCLIBC_KEY_MACH)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_POS_X), MP_ROM_INT(TINY_BCLIBC_KEY_POS_X)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_POS_Y), MP_ROM_INT(TINY_BCLIBC_KEY_POS_Y)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_POS_Z), MP_ROM_INT(TINY_BCLIBC_KEY_POS_Z)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_VEL_X), MP_ROM_INT(TINY_BCLIBC_KEY_VEL_X)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_VEL_Y), MP_ROM_INT(TINY_BCLIBC_KEY_VEL_Y)},
    {MP_ROM_QSTR(MP_QSTR_INTERP_VEL_Z), MP_ROM_INT(TINY_BCLIBC_KEY_VEL_Z)},
    /* trajectory tuple field indices */
    {MP_ROM_QSTR(MP_QSTR_T_TIME), MP_ROM_INT(0)},
    {MP_ROM_QSTR(MP_QSTR_T_DISTANCE), MP_ROM_INT(1)},
    {MP_ROM_QSTR(MP_QSTR_T_VELOCITY), MP_ROM_INT(2)},
    {MP_ROM_QSTR(MP_QSTR_T_MACH), MP_ROM_INT(3)},
    {MP_ROM_QSTR(MP_QSTR_T_HEIGHT), MP_ROM_INT(4)},
    {MP_ROM_QSTR(MP_QSTR_T_SLANT_HEIGHT), MP_ROM_INT(5)},
    {MP_ROM_QSTR(MP_QSTR_T_DROP_ANGLE), MP_ROM_INT(6)},
    {MP_ROM_QSTR(MP_QSTR_T_WINDAGE), MP_ROM_INT(7)},
    {MP_ROM_QSTR(MP_QSTR_T_WINDAGE_ANGLE), MP_ROM_INT(8)},
    {MP_ROM_QSTR(MP_QSTR_T_SLANT_DISTANCE), MP_ROM_INT(9)},
    {MP_ROM_QSTR(MP_QSTR_T_ANGLE), MP_ROM_INT(10)},
    {MP_ROM_QSTR(MP_QSTR_T_DENSITY_RATIO), MP_ROM_INT(11)},
    {MP_ROM_QSTR(MP_QSTR_T_DRAG), MP_ROM_INT(12)},
    {MP_ROM_QSTR(MP_QSTR_T_ENERGY), MP_ROM_INT(13)},
    {MP_ROM_QSTR(MP_QSTR_T_OGW), MP_ROM_INT(14)},
    {MP_ROM_QSTR(MP_QSTR_T_FLAG), MP_ROM_INT(15)},
};
static MP_DEFINE_CONST_DICT(bclibc_module_globals, bclibc_module_globals_table);

const mp_obj_module_t tiny_bclibc_module = {
    .base = {&mp_type_module},
    .globals = (mp_obj_dict_t *)&bclibc_module_globals,
};

MP_REGISTER_MODULE(MP_QSTR__tiny_bclibc, tiny_bclibc_module);

#endif /* BCLIBC_BUILD_NATMOD */
