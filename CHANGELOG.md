# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `find_zero_angle_ridder(shot, dist_ft)` and `zero_point_ridder(shot, dist_ft)` in all three backends (natmod / usermod
  `src/tiny_bclibc_mp.c` + `src/tiny_bclibc.py`, ffimod `_tiny_bclibc.py`): the plain Ridder-only zero searches of the core
  (`tiny_bclibc_find_zero_angle_ridder` / `_find_zero_point_ridder`, no Newton step, no altitude-limit lift; a target beyond the
  maximum range raises `ValueError`). `find_zero_angle` / `zero_point` are unchanged (Newton with Ridder fallback).

### Changed
- `integrate` / `integrate_stream` (bclibc #68, all backends): a flight stopped on a limit now ends with the terminal row (flag 0,
  at the event; `steep_down_45` 6 rows, `min_velocity_stop` 10 rows in the convergence fixture) and the start row is always
  recorded (flag 0 when neither a range step nor a time step is requested; it used to be dropped). The stream callback gets the
  terminal row last. No wrapper adds or removes a row.
- `Request(...)` (ffimod and natmod / usermod facades): `range_step_ft=0` no longer raises `ZeroDivisionError` (only the start,
  event and terminal rows, or a time schedule sized for 20 s of flight, are reserved).

### Tests
- `tests/test_convergence.py`: the `tiny-no-terminal-row` strict-xfail finding is removed (`FINDINGS` is empty): 209 supported cases
  pass, 0 xfail, 4 lofted skipped (CPython and MicroPython, FFI double precision).
- `tests/test_bclibc.py`: start row / terminal row checks (limit stop, stream, range limit without terminal row, no-step table).

### Chores
- Bumped the `bclibc` submodule from 6d62dbd to 8b49e3f (bclibc main: #68 tiny `integrate` / `integrate_stream` emit the terminal row of a
  limit stop and always the start row).
- Bumped the `bclibc` submodule from ab68dd7 to 6d62dbd (bclibc main: #64 adaptive engines end a flight at the limit event, #65 raw
  `mach` of `tiny_bclibc` is the speed of sound, #66 rows of one step in time order with flags ALL, #67 ZERO_DOWN root kept at the end of
  a truncated step; `tiny_bclibc_find_apex` returns status 5 for a barrel elevation <= 0). `find_apex` of every backend raises
  `ValueError` for it (all non-zero statuses are `ValueError`s; test in `tests/test_bclibc.py`).
- Bumped the `bclibc` submodule from `v2.2.1` (e0f9da2) to ab68dd7 (bclibc main, 130 commits later). `tiny_bclibc` changes in it:
  exact canted-frame zero and max-range searches, absolute-altitude atmosphere in the rows (`density_ratio` of a row at a non-zero
  altitude), time rows end at the range limit, Ridder-only zero entries, vacuum / gravity validation. The existing tests print the same
  results before and after (natmod x64 and FFI, `tests/test_bclibc.py` / `tests/test_ffi.py`: 19 PASS, 0 FAIL both).

### Fixed
- natmod: the new core calls `asinf` and `hypotf`; the fdlibm link routes (x64, x86, RISC-V, Xtensa) had neither (`LinkError: undefined
  symbol: hypotf, asinf`). `asinfacosf.c` is added to the fdlibm sources and `src/math_shim.c` provides `hypotf` (also on RISC-V and
  Xtensa, which now build `math_shim.c`). The natmod ARM builds link newlib, which has both.
- usermod: the same `hypotf` is missing in the qemu port's MicroPython libm (CI: `undefined reference to hypotf`, armv7m / QEMU).
  `src/hypotf_shim.c` (weak, GNU C on a non-Linux/non-Apple target only) is added to the usermod sources (`micropython.mk`,
  `micropython.cmake`). Verified by linking `ports/qemu` MPS2_AN385 with the usermod.
- ffimod: `Request` keeps the range limit and step in `real_t` (as the C struct) instead of float32. A 25 m limit with a 5 m step
  lost the row at the limit in the double-precision build (5 rows, not 6), because `5 * float32(step) > float32(limit)`.
  Regression test in `tests/test_ffi.py`.

### Tests
- `tests/test_convergence.py` (second revision, bclibc 6d62dbd): the Ridder-only `find_zero_angle` / `find_zero_point` ops are run
  (non-lofted; the 4 lofted cases stay explicit skips: tiny_bclibc has no lofted search); the raw-`mach` adaptation
  (`row.velocity / row.mach`) is gone (`integrate_at`'s raw mach is the speed of sound in ft/s on every backend); the findings
  `tiny-flag-row-order` and the position part of `adaptive-stop-overshoot` are resolved. One strict xfail is left,
  `tiny-no-terminal-row`: `tiny_bclibc_integrate` still writes no terminal row (flag 0) at a minimum-altitude / minimum-velocity
  stop (steep_down_45, min_velocity_stop: 5 rows vs 6, 9 vs 10; every other row is the spec's). `check_matrix` now fails on ANY public
  callable of the module that is not in the matrix. Result, double-precision FFI (CPython and MicroPython unix): 207 passed,
  2 xfailed, 4 skipped (lofted), 0 failed.
- `tests/test_convergence.py`: the shared bclibc convergence fixture (`bclibc/tests/convergence/convergence.json`, schema 1) run through
  the Python API with an explicit support matrix (only Tsitouras, no Ridder-only zero ops), strict-xfail registry of known
  disagreements, double-precision FFI build as the gate, single-precision builds reported only. See the header of the file.

### CI
- `natmod.yml`: the x64 test leg builds `libtiny_bclibc.so` and runs the convergence test (CPython and, if the host has `ffi`,
  MicroPython) and `tests/test_ffi.py`; the path filter now includes `ffimod/`, `src/` and `tests/`.

## [2.0.0-beta.9] - 2026-11-21

### Chores
- Bumped the `bclibc` submodule to `v2.2.1`. `tiny_bclibc`, the only part of it built here (natmod, usermod, ffimod), is unchanged

## [2.0.0-beta.8] - 2026-11-20

### Chores
- Bumped the `bclibc` submodule to `v2.2.0`. `tiny_bclibc`, the only part of it built here (natmod, usermod, ffimod), is unchanged
  since `v2.1.0`: the release is in the C ABI (`bclibc_ffi.h`), which none of them uses.

### CI
- `usermod.yml`: the unix-mipsel job installs `qemu-user-binfmt`, `qemu-user-static` is gone from `ubuntu-latest` (Ubuntu 26.04)

## [2.0.0-beta.7] - 2026-11-18

### Chores
- Bumped the `bclibc` submodule to `v2.1.0`: the zero search no longer depends on the early-termination limits
  (`cMaximumDrop`, `cMinimumAltitude`), and a zero beyond the maximum range is an out-of-range error

### CI
- Added a `musllinux_1_2_aarch64` (static) unix usermod build + test row to `cibuildmp.toml` and `usermod.yml`
- `natmod.yml` no longer runs on its own for a tag push: it shared its concurrency group with the run `release.yml` makes
  through `workflow_call`, so the standalone run cancelled the release build

## [2.0.0-beta.6] - 2026-10-03

### Chores
- Bumped the `bclibc` submodule to `v2.0.0`

## [2.0.0-beta.5] - 2026-10-01

### Chores
- Bumped the `bclibc` submodule to `v2.0.0-rc.4`

## [2.0.0-beta.4] - 2026-09-24

### Chores
- Bumped the `bclibc` submodule to `v2.0.0-rc.2`

## [2.0.0-beta.3] - 2026-09-22

### Changed
- Bumped the `bclibc` submodule to `v2.0.0-rc.1` (the embedded RK45 methods'
  thread-local tolerance/stats API is replaced by stateful integrator classes
  in bclibc's own C++ core). No change here: `tiny_bclibc` itself is
  untouched by this bump, and this repo's own code never used the replaced
  API.

## [2.0.0-beta.2] - 2026-09-21

### Changed

- Bumped the `bclibc` submodule to pick up `tiny_bclibc`'s switch from Cash-Karp to
  Tsitouras 5(4) as its baked-in adaptive integrator (used by every integration entry
  point: `integrate`/`integrate_stream`/`integrate_at`, `find_zero_angle`'s GSS/Ridder's
  bracket search, and `find_apex`). Validated across this repo's own suite (`test_ffi.py`
  via the `ffimod` CPython backend) and benchmarked with `tests/aim.py` and
  `tests/tiny_bclibc_bench.py` against the previous Cash-Karp build: within noise on both
  wall-clock and accepted-step counts for smooth trajectories — a wash, not a regression
  or a speedup. See [bclibc's tiny_bclibc README](https://github.com/ballistics-lab/bclibc/blob/main/tiny_bclibc/README.md#adaptive-integration-tsitouras)
  for the measured numbers. Further bumped to pick up two real bugs the Tsitouras switch
  exposed and bclibc then fixed: a wind-boundary step-limiting Zeno's-paradox hang on 3+
  wind-zone shots, and a missed ZERO_UP/ZERO_DOWN event pair when both crossings fall inside
  one (Tsitouras's larger) accepted interval. See bclibc's CHANGELOG for the full writeup and
  its "Known issues" note on a small residual cross-implementation rounding difference
  between `tiny_bclibc`'s C port and bclibc's own C++ Tsitouras engine. Further bumped again
  for a fix aligning `tiny_bclibc`'s per-stage Tsitouras accumulation order with the C++
  engine's (unscaled weighted sum first, single `dt`-scale, single add — instead of folding
  `dt` into each term and adding it straight onto the much larger position/velocity base).
  Re-validated with `test_ffi.py` (19/19 checks pass, `ffimod` CPython backend, double
  precision) after rebuilding against the new commit. See bclibc's CHANGELOG for what this
  fix did and did not close — it isn't a full fix for the cross-implementation rounding
  difference noted above, just a reduction of it for well-conditioned shots. Bumped once
  more for the actual root-cause fix: `tiny_bclibc`'s MACH-crossing interpolation linearly
  interpolated the mach *ratio* between accepted-step endpoints instead of reconstructing it
  from Hermite-derived velocity and a linearly-interpolated speed of sound (the way bclibc's
  C++ engine does it), costing real accuracy specifically at MACH crossings. Re-validated
  again with `test_ffi.py` (19/19 checks pass).

### Fixed

- `src/bench_mp.h`'s FLOPS micro-benchmark functions cast their return value through
  `(mp_float_t)` before `mp_obj_new_float()`, unlike every other call site in this codebase
  (`tiny_bclibc_mp.c`), which just calls `mp_obj_new_float(v)` and lets its own internal
  `(double)(v)` cast handle it. `mp_float_t` isn't actually guaranteed in scope for a
  dynruntime.mk natmod build, and on 3 of the natmod CI matrix's architectures (`rv32imc`,
  `rv64imc`, `xtensa` — worked by chance elsewhere) it wasn't, breaking the `(mp_float_t)sink`
  cast's parse and cascading into a build failure. Unrelated to the `bclibc` bump above — a
  pre-existing bug in this repo's own recently-added flops-bench code, just never previously
  exercised by CI on those three architectures since the file was added. Fixed by matching the
  established convention: drop the redundant cast.

### Added

- High-level `zero(shot, distance_ft)`, `aim(shot, distance_ft)`, and
  `fire(shot, request)` across the natmod, usermod, and unix FFI variants.
  They operate on the existing zero-copy `Shot`/`Request` buffers; `aim()`
  retains the terminal point from the winning zero-solver iteration rather
  than re-integrating it.

## [2.0.0-beta.1] - 2026-09-17

#### `usermod/manifest.py`, `usermod/micropython.mk`, `usermod/micropython.cmake`, `src/bclibc_bcp.py` — `BCLIBC_BCP=1` build flag (BACKLOG Epic 1)

First step towards the Ballistic Co-Processor (BCP) firmware — a
`tiny_bclibc` build that serves calls to a host over a framed command
protocol (see [`BACKLOG.md`](BACKLOG.md)). Off by default; without the flag
neither the marker nor the application is built in.

`BCLIBC_BCP=1`, on the make command line or in the environment, switches
both halves at once: `usermod/manifest.py` reads it from `os.environ` and
freezes `src/bclibc_bcp.py` (a placeholder for now), and
`usermod/micropython.mk`/`.cmake` compile the native module with
`BCLIBC_BCP` defined, which adds a `_tiny_bclibc.BCP` marker that
`bclibc_bcp.py` imports — a firmware with the `.py` half but not the C half
fails at `import bclibc_bcp` instead of running half-built. The environment,
not a `makemanifest.py` `-v` variable, because those are path substitutions
only; GNU make exports command-line variables to the recipes that run
`makemanifest.py` and, on rp2/esp32, `cmake`, so `make BCLIBC_BCP=1` needs no
further plumbing. The CMake side also appends the define to
`MICROPY_CPP_DEF_EXTRA`: `py/mkrules.cmake`'s QSTR preprocessing does not see
usermod INTERFACE definitions, and without it RPI_PICO2 failed with
`MP_QSTR_* undeclared`. A separate manifest adding the C half via
`c_module()` was tried first and dropped: `py/manifest.mk` (v1.29.0) merges
those paths with a plain `USER_C_MODULES :=`, which GNU make ignores when
`USER_C_MODULES` is on the command line, silently losing the C half on every
Make port.

Through cibuildmp, `CIBMP_EXTRA_MAKE_ARGS="BCLIBC_BCP=1"` (same mechanism as
`natmod.yml`'s `RP2350=1`). Verified: unix with and without the flag
(`tests/test_bclibc.py` 18/18 PASS both ways, marker and module present only
with it), rp2 RPI_PICO2 locally with the flag from the environment and from
the make command line, and in cibuildmp's Docker for
`v1.29.0-qemu-MPS2_AN385` (`bclibc_module_globals_table` 360 B vs 352 B
without the marker, `bclibc_bcp` frozen) and `v1.29.0-rp2-RPI_PICO2`
(`bclibc_bcp` frozen). No CI job builds it yet. Switching the flag needs a
fresh build directory — Make does not rebuild on a `CFLAGS` change, CMake
reads the environment at configure time only. See
[`README.md`](README.md#bcp-build-bclibc_bcp1-work-in-progress).

## [1.2.3] - 2026-09-14

### Fixed

#### `natmod/Makefile` — new `RP2350=1` override for armv7emsp float-ABI mismatch

`dynruntime.mk`'s `armv7emsp` branch hardcodes `-mfloat-abi=hard`, correct
for this ARCH's other real targets (STM32/Cortex-M4F) but wrong for rp2's
`RPI_PICO2`/`RPI_PICO2_W` (Cortex-M33): pico-sdk builds that firmware
`-mfloat-abi=softfp`. Every float crossing the `mp_fun_table` boundary
(`mp_obj_new_float_from_d`, `mp_obj_get_float_to_d`, natmod function
args/returns) was silently corrupted by the mismatch — confirmed live on
real RPI_PICO2 hardware: `integrate_at()`/`find_apex()` always raised
`"interception error"` because the incoming target distance decoded as
garbage. Same failure mode upstream independently documents in
[micropython#19279](https://github.com/micropython/micropython/issues/19279)
(open) / [#19661](https://github.com/micropython/micropython/pull/19661)
(open, fixes it from the firmware side via pico-sdk 2.3.0's
`PICO_HARD_FLOAT_ABI`).

`make ARCH=armv7emsp RP2350=1 dist` now filters `-mfloat-abi=hard` out of
`CFLAGS`/`CFLAGS_ARCH` and re-adds `-mfloat-abi=softfp`, then redoes
`LINK_RUNTIME=1`'s own `libgcc.a`/`libm.a` multilib resolution against the
corrected flags (its result was baked in earlier in `dynruntime.mk`, before
the override took effect, and a stray leftover `-mfloat-abi=hard` alongside
the added `softfp` was enough to make that probe fall back to a non-thumb
multilib entirely and fail to link). Verified on real RPI_PICO2 hardware:
`find_zero_angle()`'s elevation (`0.1434°`) and `find_apex()`'s apex
(`532.1 ft, 0.6 ft`) now match every other platform exactly — see
[`benches.md`](benches.md).

This is opt-in, not the new default for `ARCH=armv7emsp`: an earlier
version of this fix flipped the ARCH-wide default to `softfp`, which broke
`test (armv7emsp / 32-bit ARM Linux)` in CI — that job's `ubuntu-24.04-arm`
host is hard-float (same as STM32F4), and the on-disk `.mpy` format has no
room to tag *which* `armv7emsp` ABI a build targets (`arch_flags` in
`py/persistentcode.c` is hardcoded to RV32's own extension bits; any other
arch with it set hits an unconditional `incompatible .mpy file` error), so
`tools/build_release_assets.py`'s `package.json` generation can't publish a
`hard` and a `softfp` `armv7emsp` build side by side either — it refuses
outright on the duplicate arch tag. RP2350 users build their own with
`RP2350=1`; see [`README.md`](README.md#rp2350-rp2s-rpi_pico2rpi_pico2_w-needs-a-separate-build).

### Added

#### `natmod.yml`, `release.yml`, `tools/build_release_assets.py` — RP2350 gets its own release asset

Tagged releases now also publish RP2350's `armv7emsp`/softfp build, so
`RP2350=1` users don't have to build it themselves. It can't be a second
entry in the main `package.json` — see the `Fixed` entry above for why the
`.mpy` format and `build_release_assets.py`'s arch-tag scheme can't tell it
apart from the regular hard-float `armv7emsp` build — so it ships as its
own asset + manifest pair instead: `tiny_bclibc.rp2350.mpy` +
`package.rp2350.json`.

`natmod.yml` gained a `build-rp2350` job (`ARCH=armv7emsp`,
`CIBMP_EXTRA_MAKE_ARGS: RP2350=1`) alongside the regular `build` matrix,
uploading under the exact artifact name `natmod-armv7emsp-rp2350` rather
than the `tiny-bclibc-*` pattern the regular build uses — release.yml's
manifest-assembly step globs that pattern and would otherwise pick up
both armv7emsp variants and trip `build_release_assets.py`'s
duplicate-arch guard. `release.yml` downloads it separately and feeds it
through the same script with two new flags: `--asset-name
tiny_bclibc.rp2350.mpy` (rename the output instead of deriving it from
the arch tag) and `--manifest-name package.rp2350.json` (write a second,
non-default manifest instead of `package.json`). RP2350 boards install it
with `mip`/`mpremote mip install` pointed directly at that manifest's
release URL instead of the default `package.json` — see
[`README.md`](README.md#rp2350-rp2s-rpi_pico2rpi_pico2_w-needs-a-separate-build).

#### `tests/tiny_bclibc_bench.py` — p95/p99 in timing output

`benches.md`'s `integrate_at()` numbers on RP2350 (`armv7emsp`, hardware
FPU) show a large min/max spread (437–4736 µs, ~11×) relative to the
average — for a coprocessor where worst-case latency matters more than
the mean, avg/min/max alone doesn't say whether that's a rare outlier or
a real chunk of the distribution. Added a small nearest-rank
`_percentile()` helper (plain sort, no imports) and wired `p95_us`/
`p99_us` into all four timing benchmarks (`integrate`, `integrate_at`,
`find_zero_angle`, `find_apex`); `integrate()`'s 10-iteration and
`find_zero_angle`/`find_apex`'s 50-iteration sample sizes make `p99`
degenerate close to `max` (still honest, just low-resolution at that
end) — `integrate_at()`'s 500×5 = 2500 samples give both percentiles
real resolution.

## [1.2.2] - 2026-09-14

### Changed

- Pin `bclibc@v1.1.8`

#### `natmod.yml`, `usermod.yml`, `cibuildmp.toml` — MicroPython v1.28.0 → v1.29.0

Every `v1.28.0` build identifier, `mpy_tag` default and `MPY_TAG` fallback
now targets `v1.29.0`; all of them (natmod's 10 ARCHes, every usermod
port/board row) exist for `v1.29.0` in cibuildmp v0.7.3's
`build-platforms.toml`. The esp32 row now gets ESP-IDF v5.5.2 (what
`ports/esp32/README.md` recommends for v1.29.0), chosen per tag by cibuildmp.
`dynruntime.mk` in v1.29.0 still has no `aarch64` ARCH, so natmod's aarch64
gap is unchanged. README build instructions updated to match.

#### `natmod.yml` — `test-arm-linux` builds its armhf host through cibuildmp

The tarball fetch, apt `gcc-arm-linux-gnueabihf` cross toolchain, explicit
mpy-cross and hand-rolled `make ports/unix` steps are replaced by one stock
cibuildmp build of `$MPY_TAG-manylinux_2_31_armv7l`
(`CIBMP_NO_USER_C_MODULES=1`, `package-dir: natmod/ci`) — the same route
o-murphy/micropython-wasm3's natmod `test` job takes for its x64/x86 hosts.
`LDFLAGS_EXTRA=-static` and the armv7emsp row's
`CFLAGS_EXTRA=-DMICROPY_FLOAT_IMPL=MICROPY_FLOAT_IMPL_FLOAT` ride in via
`CIBMP_EXTRA_MAKE_ARGS`; `MICROPY_PY_FFI=0`/`MICROPY_PY_BTREE=0` are dropped,
since the manylinux image carries armhf libffi.

#### `natmod.yml` — `test` job's x64/x86 hosts built through cibuildmp

MicroPython v1.29.0 retired `MICROPY_FORCE_32BIT` (upstream `80705342e`): x86
is a cross-compilation target now, and the flag only warns and builds a 64-bit
host. The x86 leg's `make ... MICROPY_FORCE_32BIT=1` therefore produced an x64
interpreter that rejected the x86 `.mpy` with `ValueError: incompatible .mpy
arch`. Both unix legs now build a stock `$MPY_TAG-manylinux_2_28_x86_64` /
`$MPY_TAG-manylinux_2_28_i686` host through cibuildmp
(`CIBMP_NO_USER_C_MODULES=1`, `package-dir: natmod/ci`), as
o-murphy/micropython-wasm3 does, replacing the tarball fetch, apt
`libffi-dev`/`gcc-multilib`/`libffi-dev:i386` and plain `make` steps; the test
step runs `file` on the host first. The QEMU leg keeps its tarball fetch.
README's x86 cross-compiler is now `gcc-i686-linux-gnu`, which v1.29.0's
`dynruntime.mk` expects (`CROSS = i686-linux-gnu-`).

### Added

#### `usermod.yml`, `cibuildmp.toml` — RP2040: RPI_PICO_W built and tested alongside RPI_PICO

`build-test-rp2040` is now a two-row matrix (`RPI_PICO`, `RPI_PICO_W`) instead
of a single hardcoded job: both boards are the same RP2040 silicon, and
`rp2040py`'s own `--board pico_w` gives the emulator the onboard CYW43439 the
`RPI_PICO_W` firmware expects, so exercising it costs one more matrix row, not
a second job. `cibuildmp.toml`'s `build` list picks up
`v1.28.0-rp2-RPI_PICO_W` next to the existing `RPI_PICO` entry.
`tests/test_bclibc.py` doesn't touch networking, so this is board-firmware
build+boot coverage, not a second functional test of the library.

#### `usermod.yml`, `cibuildmp.toml` — RP2350: RPI_PICO2 / RPI_PICO2_W, build-only

A new `build-rp2350` matrix job builds `v1.28.0-rp2-RPI_PICO2` and
`v1.28.0-rp2-RPI_PICO2_W` (Cortex-M33, not RP2040) and uploads the firmware
as an artifact. Build-only, same as `build-esp32`: `rp2040py` emulates
RP2040 only (its own name and docs say so explicitly), and no RP2350 CI
emulator exists anywhere here, so there is nothing to run the firmware on
in CI. cibuildmp's rp2 driver needs no separate RP2350 toolchain pin --
the Pico SDK it builds against is vendored by the MicroPython release
tarball itself, same as every other rp2 board.

#### `usermod.yml` — Windows x86 / x64 / arm64, built and tested natively

A new `build-test-windows` matrix job builds `ports/windows` with
`USER_C_MODULES` under MSYS2 (MINGW32 for x86, MINGW64 for x64, CLANGARM64 for
arm64) and runs `tests/test_bclibc.py` on the machine that built it — x86 and x64
on `windows-latest` (WOW64 runs the 32-bit exe with no emulation layer), arm64 on
`windows-11-arm`. This is coverage `natmod.yml` cannot provide even in principle:
`ports/windows/mpconfigport.h` sets `MICROPY_EMIT_X64 (0)` and
`py/persistentcode.c` gates `.mpy` native-code loading on
`MICROPY_EMIT_MACHINE_CODE`, so a natmod `.mpy` has nothing to load into on this
port whatever ARCH it was built for.

The recipe (and in particular the four CLANGARM64 overrides — `LDFLAGS_ARCH`
because lld rejects `--cref`, `COMPILER_TARGET` because the gcc-compat wrapper's
`-dumpmachine` doesn't contain "mingw", `STRIP=""`/`SIZE="true"` because that
toolchain ships neither binary) is transplanted from `o-murphy/micropython-wasm3`
and `o-murphy/a7p`, which run this exact combination green. The arm64 row also
passes `CFLAGS_EXTRA=-Wno-error`, because MicroPython's *own* `py/binary.c` and
`shared/runtime/gchelper_generic.c` do not survive the port's gcc-tuned `-Werror`
warning set under clang. Nothing of this repo's is exempted by that: the x86/x64
rows keep `-Werror`, and `src/tiny_bclibc_mp.c` plus the `bclibc` sources were
separately confirmed to compile clean under the port's exact set
(`-Wall -Wpointer-arith -Wdouble-promotion -Werror`, double precision).

### Changed

#### `natmod.yml`, `usermod.yml`, `cibuildmp.toml` — `ballistics-lab/cibuildmp` bumped to v0.6.1; mipsel identifier renamed

Every `uses: ballistics-lab/cibuildmp@` pin (both workflows) moves from
`v0.5.0` to `v0.6.1`. cibuildmp v0.6.0 is a breaking release for the mipsel
cell: Debian 13 "Trixie" dropped the mipsel port, so cibuildmp's mipsel
Dockerfile now pins a Bootlin tarball (`mips32el--glibc--stable-2025.08-1`,
gcc 14.3.0, glibc 2.41-70) instead of apt packages, and every identifier
naming that cell is renamed accordingly — `manylinux_2_39_mipsel` →
`manylinux_2_41_mipsel`, with no backward-compatible alias. `cibuildmp.toml`'s
`build` list and `usermod.yml`'s `build-test-unix-mipsel` job (build input,
binary path, and artifact path all embed the identifier) are updated to the
new name. v0.6.1 itself is a fix-only release (natmod's `x86` multilib
package pin, qemu's `POWERNV9` toolchain) that does not otherwise change
identifiers this repo builds.

#### `natmod/Makefile`, `usermod/micropython.mk`, `usermod/micropython.cmake` — always single precision, no more `MP_BCLIBC_PRECISION` knob

`tiny_bclibc` no longer builds a double-precision variant at all, on any target.
`natmod/Makefile` unconditionally defines `TINY_BCLIBC_SINGLE_PRECISION` and
`TINY_BCLIBC_FAST_ZERO_FIND` for every `ARCH` — including `armv7emdp`, which still
exists as its own `ARCH` (a real Cortex-M7 double-precision-FPU target with its own
`MP_NATIVE_ARCH_*` identifier) but no longer gets a wider-precision library build for
it. The `_sp`/`_dp` split in `natmod/`'s `MOD`/`BUILD` naming is gone with it: every
arch now builds into a plain `natmod/build/<arch>/`, e.g. `build/x64/` instead of
`build/x64_dp/`. `usermod/micropython.mk` and `usermod/micropython.cmake` drop the
`MP_BCLIBC_PRECISION=double` override path the same way — both are single-precision
unconditionally now, with nothing left to pass on the port's own build command line.
See the "Float32 vs Float64 precision comparison" section of `README.md` for the
measurements (max ~0.1 cm drop deviation at 3000 m) that justified dropping double
precision as a supported build entirely rather than keeping it as an opt-in.

`natmod.yml`'s `test`/`test-arm-linux` matrices and the `armv6m` `mklittlefs` job
updated their `build_dir` values to match (`x64_dp` → `x64`, `armv7emsp_sp` →
`armv7emsp`, etc.) — the `host_float`/`MICROPY_FLOAT_IMPL` overrides in
`test-arm-linux` are unrelated and unchanged: that axis is `dynruntime.mk`'s own
per-`ARCH` choice of `mp_float_t` width (the *interpreter's* float, not
`tiny_bclibc`'s own math precision) and still differs between `armv7emsp` and
`armv7emdp` regardless of this change. `usermod.yml` drops every
`extra_make_args: MP_BCLIBC_PRECISION=...` input (`build-test-unix`,
`build-test-qemu-armv7m`, `build-test-wasm`, `build-test-windows`) — the knob those
inputs targeted no longer exists.

`ffimod/` is deliberately untouched: it compiles `bclibc/tiny_bclibc` directly (no
`TINY_BCLIBC_SINGLE_PRECISION` define either way) and keeps its own separate,
runtime-selectable `MP_BCLIBC_PRECISION` mechanism for host-side FFI use, independent
of the natmod/usermod build-time knob removed here.

#### `natmod.yml`/`usermod.yml` — every native-ci action re-pinned to `v0.2.0`

Every `ballistics-lab/micropython-native-ci` action reference (both
workflows) now points at the `v0.2.0` tag instead of a mix of the
`v0.1.0` tag (for the actions that predate this session:
`fetch-micropython`, `build-natmod-arch`) and the
`claude/usermod-shared-action-kwulzv` development branch (for everything
added this session). `build-natmod-arch` also drops the `-arch` suffix
(`build-natmod`) now that a tag past the rename exists — the last
consumer-visible piece of that rename left unfinished. No behavior
change: `v0.2.0` is exactly what that branch contained, squash-merged.

#### `usermod.yml` — unix and Windows builds now delegate to shared actions

`build-test-unix` and `build-test-windows` no longer carry their own
apt/cross-compile/deplibs/MSYS2 recipe inline — both now call
`build-usermod-unix` and `build-usermod-windows` from
[`ballistics-lab/micropython-native-ci`](https://github.com/ballistics-lab/micropython-native-ci),
the same repo `natmod.yml`'s own per-arch dispatch already used. The unix
action already existed there but had never actually been wired up from any
consuming repo; the Windows one is new, extracted from this exact recipe
(including the four CLANGARM64 overrides). No behavior change: matrix
arches, runners, `MP_BCLIBC_PRECISION=double`, and every build path stay
exactly what they were — this is CI plumbing catching up to an action that
already existed, not a new capability.

#### `usermod.yml` — wasm build now delegates to a shared action too

`build-test-wasm` no longer carries its own inline emsdk-install/build
recipe — it now calls `build-usermod-webassembly` from
[`ballistics-lab/micropython-native-ci`](https://github.com/ballistics-lab/micropython-native-ci),
same as the unix/Windows jobs already did. The job also switched its
checkout from `clone-micropython` (`submodules: lib/micropython-lib`) to
`fetch-micropython`: `o-murphy/micropython-wasm3`'s own webassembly job
proved, green, on the exact combined-manifest change below, that the
release tarball already vendors what the `pyscript` variant's default
manifest needs — the submodule clone was carried over from this job's
original Docker-based recipe and was never actually load-bearing. The
"Write combined FROZEN_MANIFEST" step (see Fixed, below) stays
caller-side, same as every other consumer of this action.

#### `usermod.yml` — rp2040 checkout simplified to fetch-micropython

`build-test-rp2040` no longer checks out MicroPython via `clone-micropython`
with an explicit submodule list plus `pico_sdk_submodules: "true"` — plain
`fetch-micropython` now suffices. The earlier "Cannot find source file:
.../lib/mbedtls/library/aes.c" failure that justified the original
submodule list was against an *incomplete* `clone-micropython` `submodules:`
value, not evidence a git clone was ever required — the release tarball
already vendors every `lib/` this port's `CMakeLists.txt` needs.
`pico_sdk_submodules` was never load-bearing either:
`ports/rp2/CMakeLists.txt` explicitly redirects
`PICO_TINYUSB_PATH`/`PICO_LWIP_PATH`/`PICO_BTSTACK_PATH`/
`PICO_CYW43_DRIVER_PATH` at `${MICROPY_DIR}/lib/<name>` (MicroPython's own
top-level submodules) rather than pico-sdk's own nested vendored copies, so
pico-sdk's internal submodule tree is never actually touched by this build.
`o-murphy/micropython-wasm3`'s own rp2 row proved this, green, on the same
`BOARD=RPI_PICO` with plain `fetch-micropython` and no submodule handling
at all.

#### `usermod.yml` — rp2040 build now delegates to a shared action too

`build-test-rp2040` no longer carries its own inline toolchain-install/
mpy-cross/port-build recipe — it now calls `build-usermod-rp2040` from
[`ballistics-lab/micropython-native-ci`](https://github.com/ballistics-lab/micropython-native-ci),
same as the unix/Windows/wasm jobs above. No behavior change: `board`,
`user_c_modules` and `frozen_manifest` all already matched the action's
own defaults exactly, so this job's call needs no input overrides at all.

#### `usermod.yml` — qemu-armv7m build now delegates to a shared action too

`build-test-qemu-armv7m` no longer carries its own inline arm-none-eabi
toolchain-install/mpy-cross/port-build recipe — it now calls
`build-usermod-armv7m` from
[`ballistics-lab/micropython-native-ci`](https://github.com/ballistics-lab/micropython-native-ci)
(named after the target architecture, not the QEMU test mechanism — see
that action's own header), same as the unix/Windows/wasm/rp2040 jobs
above. `qemu-system-arm` and `pyserial` stay caller-side: neither is a
build dependency (QEMU only runs the resulting firmware), same split the
rp2040 action already uses for the rp2040py emulator. `build_dir:
build-MPS2_AN385` keeps the resulting path exactly where the Run tests
step already expects it — no `BUILD=` override in the plain `make`
invocation this replaces either.

#### `usermod.yml` — esp32 build now delegates to a shared action too

`build-esp32` no longer carries its own inline ESP-IDF install/mpy-cross/
port-build recipe — it now calls `build-usermod-esp32` from the same
[`ballistics-lab/micropython-native-ci`](https://github.com/ballistics-lab/micropython-native-ci)
repo. `source esp-idf/export.sh` and the port build stay in the action's
same step (export.sh's env doesn't survive a composite action step
boundary). `build_dir: build-ESP32_GENERIC` keeps the resulting path
exactly where Upload artifact already expects it. This job also gains a
"Dump IDF build logs on failure" diagnostic for free — folded into the
action universally after `o-murphy/micropython-wasm3` hit a real failure
where idf.py's own console output swallowed the actual compiler error.

#### `natmod.yml` — ARM natmods now run on real ARM silicon, not only emulators

A new `test-arm-linux` matrix job on `ubuntu-24.04-arm` builds a 32-bit armhf
`ports/unix` interpreter and loads the `armv7emsp` and `armv7emdp` natmod
`.mpy`s into it, running the full `tests/test_bclibc.py` on each. Until now
every ARM natmod leg was emulated: `armv7m` under `qemu-system-arm`, `armv6m`
under rp2040py.

It works because `py/persistentcode.h` gives a Thumb-2 host with a
double-precision FPU `MPY_FEATURE_ARCH = MP_NATIVE_ARCH_ARMV7EMDP`, and
`MPY_FEATURE_ARCH_TEST` is a *range* (`ARMV6M <= x <= that`), not an equality —
so every ARM natmod ARCH clears the header check on an armhf host. Read back
off the built binary rather than assumed: `sys.implementation._mpy >> 10` is 8.

It covers only two of the four ARM ARCHes because the arch check says nothing
about the **float ABI**. `armv6m` and `armv7m` get no `-mfloat-abi=hard` from
`py/dynruntime.mk`, so their floats arrive in core registers while an armhf
host reads them from VFP registers per AAPCS-VFP. Measured, not predicted:
those `.mpy`s load and then return nonsense — `find_zero_angle` gave `984.252`
rad, the range in feet, instead of `0.002502`. Silently wrong, never a crash,
so those two ARCHes are deliberately excluded and keep their emulator legs.
`armv7emsp` and `armv7emdp` are hard-float and line up, each against a host
built with its own `MICROPY_FLOAT_IMPL` (`-DMICROPY_FLOAT_IMPL=` on the command
line for the single-precision one; `mpconfigvariant_common.h` guards its double
default with `#ifndef`).

This does not replace the QEMU or rp2040py legs. Those exercise the firmware
environment — no OS, the port's own libc, real flash layout. This runs
Cortex-M code inside a Linux process, proving the native module and its
relocations are correct on real ARM silicon, and nothing beyond that.

#### `usermod.yml` — x64/x86 rows, and an ESP32 build

`build-test-unix` gained `x64` and `x86` rows. Both duplicate ARCHes
`natmod.yml` already builds and runs, which this workflow's header explicitly
calls out as not its job — they are here anyway because the two build modes
fail in different ways. A usermod links against the port's own libc and its
globals live in firmware `.bss`; a natmod links against dynruntime and carries
its own. "x64 natmod passes" says nothing about the usermod path on the same
machine, and these are the only rows here where a failure is unambiguously this
repo's code rather than a toolchain or an emulator. `x86` uses
`MICROPY_FORCE_32BIT=1` with `gcc-multilib` and `libffi-dev:i386`, the same
recipe `natmod.yml`'s own x86 leg uses.

A new `build-esp32` job builds `ports/esp32` (`BOARD=ESP32_GENERIC`) with
`USER_C_MODULES` under ESP-IDF v5.5.1 — the version `ports/esp32/README.md`
names as recommended for this MicroPython release. **Build-only**, and not as a
shortcut: there is no esp32 emulator to hand a firmware image to the way
rp2040py takes a `.uf2`. It proves `tiny_bclibc` compiles and links into a real
esp32 firmware under a compiler, libc and config unlike anything else here; it
proves nothing runs.

It is not a duplicate of `natmod.yml`'s `xtensawin` leg despite the shared ISA.
That one builds a `.mpy` against dynruntime and only borrows the compiler out of
esp-idf, deliberately skipping IDF's submodules. A usermod is compiled into the
firmware, so this job clones esp-idf `--recursive`.

Written CI-first rather than verified locally, which is unusual here and worth
recording: `dl.espressif.com` and `components-file.espressif.com` are both
refused by the development environment's egress policy, so neither the toolchain
nor the IDF managed components (`espressif/mdns` always, `espressif/lan867x` for
target esp32) can be fetched there. What is known to work on the runner is
esp-idf's own `install.sh` — `natmod.yml`'s xtensawin leg has been doing exactly
that, green. The open question this job settles is whether the
managed-component fetch and the full port build follow.

#### `usermod.yml` — the aarch64 row is a plain dynamic build again

`build-test-unix-static` is now `build-test-unix`, and `MICROPY_STANDALONE=1
LDFLAGS_EXTRA=-static` applies to the `armhf` and `mipsel` rows only. On those
two it is load-bearing: the arm64 runner carries no armhf glibc and no
`/lib/ld-linux-armhf.so.3`, and `qemu-user` runs mipsel with no sysroot, so a
dynamically linked binary cannot start. `aarch64` has neither problem — it
executes natively on the machine that builds it.

The deployability argument that put it there originally does not hold up:
`release.yml` calls `natmod.yml` alone, so the usermod binary is a CI artifact
and never a release asset, and a static glibc's `dlopen` still needs the
matching shared libraries at run time. Measured rather than inferred:
`ffi.open("libm.so.6")` in a static build works on a machine carrying that
glibc — which is the machine that did not need a static binary — and is exactly
what stops working on the minimal board that did. This repo has an `ffimod/`
route that loads `libtiny_bclibc.so` through `ffi`, so that is not hypothetical.

The row now installs `libffi-dev`/`pkg-config` and links against the system
libffi, matching `o-murphy/micropython-wasm3`'s aarch64 usermod row, which has
always been built that way.

#### `usermod.yml` — armhf moved off qemu-user onto a real AArch32 runner

The `armhf` row of `build-test-unix-static` now runs on `ubuntu-24.04-arm`
instead of `ubuntu-latest`: the arm64 runner cross-builds the 32-bit binary
and then executes it on its own CPU, with no emulator and no binfmt handler
involved. That is measured, not assumed — `o-murphy/micropython-wasm3` carried
a probe job that built a statically linked, freestanding AArch32 binary and
ran it there ("RESULT: AArch32 IS supported on this runner", that repo's
usermod run #18). `mipsel` keeps `qemu-user-static`; GitHub has no mips runner.

The move is also why armhf switched from `arm-linux-gnueabi-` to
`arm-linux-gnueabihf-`. Under qemu the ABI choice was nearly free — the
emulator implements whatever ARMv5 asks for. On real ARMv8 hardware it is not:
`gnueabi` is soft-float and baselines at ARMv5TE, whose SWP/SWPB atomics ARMv8
removed outright, surviving only through the kernel's opt-in
`ARMV8_DEPRECATED` emulation. `gnueabihf` is the toolchain the probe binary was
built with, and it is what this row has always been called. `mipsel` is
untouched.

#### `natmod.yml` / `usermod.yml` — added a `push` trigger

Both workflows now run on `push` as well as `pull_request`, with the same path
filter and no branch restriction, so a plain `git push` to a work branch runs
the matrix without needing an open PR or a `workflow_dispatch` (the latter
requires `actions: write`, which not every actor pushing here has). A branch
that is also the head of an open PR gets both runs: the concurrency group keys
on `github.ref`, which differs between `refs/heads/<branch>` and
`refs/pull/<n>/merge`, so the two do not cancel each other. `release.yml` is
unchanged — it already triggers on `push` of `v*` tags.

#### `natmod.yml` / `usermod.yml` — rp2040py 0.2.4 → 0.3.1

`natmod.yml`'s `mklittlefs` step was failing outright on this branch: rp2040py's
file argument only accepted `.py`/`.js` before 0.2.5, so handing it
`natmod/build/armv6m_sp/tiny_bclibc.mpy` died with *"File must have one of the
following extensions: .py, .js"* (exit 2). 0.2.5 added `.mpy`; 0.3.1 is the
current release and the action's own inputs (`version`, `python_version`) are
unchanged across the range, as are the `mklittlefs -o` and `micropython --image`
command lines both workflows use.

#### Off cibuildmp's legacy composite actions entirely

The three remaining `.github/actions/*` uses are gone. That layer never invokes
the `cibuildmp` CLI at all — each action installs a toolchain by hand and runs
the port's own `make` — and is a permanent legacy fallback rather than a second
supported integration path (cibuildmp record 0073).

- `usermod.yml`'s `build-test-unix-mipsel` job now builds through the CLI like
  every other row, with `build: v1.28.0-manylinux_2_39_mipsel` (already listed
  in this repo's own `cibuildmp.toml`). The reason it was held back — record
  0043 keeping the vendored `MICROPY_STANDALONE=1`/`deplibs` static-libffi path
  for this one cell — is an argument the other way round: cibuildmp's own mipsel
  driver applies that path itself, gated per-arch in its source. Verified on the
  real artifact of `o-murphy/a7p`'s already-migrated equivalent job rather than
  inferred: `ELF 32-bit LSB executable, MIPS, MIPS32 rel2 ..., statically
  linked`. The `qemu-user-static` install the composite action performed for
  this arch is now an explicit step — it has to be the apt package registering a
  host-wide `binfmt_misc` handler, since the test step execs the binary as an
  ordinary host process. The job reads and uploads cibuildmp's collected
  `mpyhouse/<identifier>/` copy instead of the port's internal build tree.
- `natmod.yml`'s two `fetch-micropython` uses (the `test` matrix and the
  32-bit-ARM-host job) are now the five-line release-tarball fetch that action
  performed. Neither job runs a cibuildmp step at all — both consume the build
  job's artifact — so there is no cibuildmp-resolved checkout to point at, and
  the tarball (not a clone) is still what lets those jobs skip `make submodules`.

### Removed

#### `usermod/patches/micropython/ports/webassembly/` — dead patches, never applied

Three patches (`0001-main.c-fix-external-call-depth-unused`,
`0002-library.js-fix-interrupt-char-abi`, `0003-api.js-fix-runpython-async`) were
added alongside the first `usermod` wasm target, back when it still built the
default `standard` variant. Nothing ever applied them: there is no `git apply` /
`patch -p` step in `usermod.yml`, `natmod.yml` or `release.yml`, and the wasm job
switched to `VARIANT=pyscript` — which doesn't use `-s ASYNCIFY` and so hits none
of the three bugs. Two of them are moot upstream anyway: `main.c`'s
`external_call_depth` is now guarded by `#if MICROPY_GC_SPLIT_HEAP_AUTO`, and
`library.js`'s `mp_hal_get_interrupt_char` ccall already passes `[], []` on master.
Only the `api.js` `runPython` async fix is still open upstream, and it only matters
for `VARIANT=standard`, which this project does not build — bclibc is pure
computation, no `await`/REPL/stack-switching, so ASYNCIFY buys it nothing but a
bigger, slower `.wasm`. The rationale for `pyscript` and the upstream tracking link
([micropython/micropython#19380](https://github.com/micropython/micropython/issues/19380))
stay documented in `README.md` and in the `build-test-wasm` job comment.

### Fixed

#### `usermod.yml` — the uploaded wasm build was missing `asyncio` and 24 stdlib modules

`build-test-wasm` passed `FROZEN_MANIFEST=usermod/manifest.py` alone.
`usermod/manifest.py`'s own `try`/`except` around
`include("$(PORT_DIR)/boards/manifest.py")` only ever probes that one path,
which doesn't exist for `ports/webassembly` (it has `variants/`, not
`boards/`) — so the `except` silently swallowed it, and the port's real
default, `variants/pyscript/manifest.py`, never got included. That default
provides `asyncio` (backed by a custom JS-runtime scheduler) plus a
`require()` list of 24 stdlib/utility modules (`base64`, `collections`,
`gzip`, `os`, `pathlib`, `unittest`, `zlib`, and others). `tests/test_bclibc.py`
never imports any of them, so the gap never showed up as a test failure —
but the `.mjs`/`.wasm` this job uploads is a real build artifact, not just a
test fixture, and anyone importing `asyncio`/`os`/etc. against it hit a
plain `ImportError`. The job now writes a combined manifest
(`variants/pyscript/manifest.py` + this project's own `usermod/manifest.py`)
and passes that instead, the same pattern `o-murphy/a7p`'s own webassembly
job already uses for this exact port.

## [1.2.1] - 2026-07-28

### Fixed

#### `release.yml` — concurrency group collided with its own `natmod.yml` call

Both workflows used `group: ${{ github.workflow }}-${{ github.ref }}`. Inside a
`workflow_call`ed workflow, `github.workflow` resolves to the *caller's* name, not
the called file's own — so `natmod.yml`, when invoked from `release.yml`, computed
the exact same concurrency group as `release.yml` itself (`release-<ref>`).
`release.yml`'s `cancel-in-progress: false` meant the called workflow could never
enter its own caller's group, and the job never even started (0 jobs, run marked
failure). Switched both to a literal `natmod-`/`release-` prefix instead of the
dynamic `${{ github.workflow }}`, so the two groups can never collide regardless of
which one calls the other.

#### `natmod/Makefile` — `aarch64` was documented but never actually buildable

The `ARCH=` help comment, precision-selection, and math-library-selection blocks
all listed `aarch64` alongside `x64`/`x86`, but `dynruntime.mk` (as of MicroPython
<=v1.28) has no `ARCH=aarch64` branch at all — `make ARCH=aarch64 dist` has always
failed with `architecture 'aarch64' not supported`, regardless of anything in this
project's own Makefile. Removed the dead references; `aarch64` is already covered
separately via `usermod` (links straight into the port's build, no `dynruntime.mk`
involved) and `ffimod` (`libtiny_bclibc.so` via the `ffi` module).

### Added

#### `tools/nmip.py` — bootstrap installer for testing the tagged `package.json` scheme today

A drop-in copy of the micropython-lib#1144 branch's `mip`, installed under a
different name (`nmip`) so it doesn't collide with (or need to replace) the
frozen, unpatched `mip` already on stock firmware. Lets anyone try the per-entry
native-code compatibility tag scheme
([micropython/micropython#19532](https://github.com/micropython/micropython/pull/19532),
[micropython/micropython-lib#1144](https://github.com/micropython/micropython-lib/pull/1144))
against this project's real multi-arch release right now, without rebuilding
firmware, while the upstream PRs are still under review — see the new
"Install a released build via `mip`" section in the README.

### Changed

#### `tools/build_release_assets.py` — `--repo` is now optional; relative URLs by default

Without `--repo`, `package.json`'s `urls` entries are now bare asset filenames
instead of full `https://github.com/...` links. `mip` resolves relative URLs
against wherever it fetched `package.json` from
(`base_url = package_json_url.rpartition("/")[0]` in `_install_json`), and every
asset a GitHub release publishes — `package.json` included — lives under the same
`.../releases/download/<tag>/` path, so this stays correct across forks and repo
renames without needing to know the repo name at all. `release.yml` no longer
passes `--repo`. Pass it explicitly to get the old absolute-URL behavior back.

## [1.2.0] - 2026-07-28

#### natmod now builds a single merged `tiny_bclibc.mpy` (was two files)

`natmod/Makefile` now lists `src/tiny_bclibc.py` in `SRC` alongside the native `.c` sources,
so `dynruntime.mk`'s own merge rule produces one `tiny_bclibc.mpy` per architecture instead
of a separate `_tiny_bclibc.mpy` (native) + `tiny_bclibc.mpy` (bytecode wrapper) pair —
matching the approach already used by [a7p's own natmod build](https://github.com/o-murphy/a7p).
One file is simpler to deploy (`mip install` / copy to device / attach as a release asset).

`src/tiny_bclibc.py` gained a `try: from _tiny_bclibc import ... / except ImportError:`
fallback (mirroring a7p's `_a7p` pattern) to handle the merged build, where there's no
separate `_tiny_bclibc` module to import — the native part's `mpy_init()` already left its
functions and constants as bare globals of this same module. The usermod build (real,
separately-compiled `_tiny_bclibc` module) is unaffected.

CI (`natmod.yml`), `natmod/ci/run_qemu.py`, and `tests/precision_compare.py` updated to the
single-file layout.

#### Precision flag unified across all build systems

The precision selection is now controlled by a **single** environment / make variable:
`MP_BCLIBC_PRECISION=single|double`. This replaces the previous fragmented approach:

- `natmod/Makefile`: `PRECISION` → `MP_BCLIBC_PRECISION`
- `usermod/Makefile`: `TINY_BCLIBC_PRECISION` → `MP_BCLIBC_PRECISION`
- `usermod/micropython.cmake`: `TINY_BCLIBC_DOUBLE_PRECISION` → `MP_BCLIBC_PRECISION`
- `usermod/micropython.mk`: `MP_BCLIBC_PRECISION` kept (already aligned)
- `ffimod/_tiny_bclibc.py`: now uses `MP_BCLIBC_PRECISION` to select correct C struct layout.

All targets now consistently accept `MP_BCLIBC_PRECISION=single` or `=double`; the default
remains `double` on x64/x86 and `single` on MCU architectures. This eliminates the need
to remember different flags for different build modes and makes the user experience
uniform across the entire project.

### Fixed

#### `natmod/Makefile` — `dist` left build junk behind instead of a single `tiny_bclibc.mpy`

`dist`'s cleanup step tried to remove `$(BUILD)/$(MOD).native.mpy` — a filename
`dynruntime.mk` never actually produces. The real intermediate native-only artifact is
`$(BUILD)/$(MOD).mpy`, so `rm -f` silently removed nothing, and every build dir kept its
`.o` files, `.config.h`, and that raw native `.mpy` sitting alongside the real merged
`tiny_bclibc.mpy` output. `dist` now removes the correct file plus `$(SRC_O)`/`$(CONFIG_H)`
(the actual `dynruntime.mk` variables, not hardcoded names) — `build/<arch>_<precision>/`
now contains exactly the one file it's meant to.

#### `src/tiny_bclibc_mp.c` — `-Wdouble-promotion` in wasm_sp (Emscripten/Clang)

Emscripten adds `-Wdouble-promotion` to the compiler flags *after* `CFLAGS_USERMOD`, so
`-Wno-double-promotion` in `micropython.mk` had no effect.  When `real_t=float` the call
`mp_obj_new_float(real_t)` implicitly promotes `float → double` (because `mp_float_t` is
`double` on wasm), which triggered the error in CI.

Fixed in the usermod branch of `tiny_bclibc_mp.c` (mirroring the existing natmod fix):

```c
#undef  mp_obj_new_float
#define mp_obj_new_float(v) mp_obj_new_float_from_d((double)(v))
```

The explicit cast is a no-op for `real_t=double`; it silences the warning for
`real_t=float` without disabling the diagnostic globally.

#### `usermod/Makefile` — Docker targets failed with `:ro` volume mounts

`mpy-cross` (`make -C /mpy/mpy-cross`) writes its build output into the source tree,
and `libtoolize --copy` writes into `lib/libffi/m4/`.  Both failed when `/mpy` was
mounted read-only.

Fixed by copying the entire MicroPython tree to a writable `/mpy_build` at container
startup (`cp -r /mpy /mpy_build`) and running all in-container commands against
`/mpy_build`.  Applied to all six Docker-based targets (x86, x86sp, armhf, armhfsp,
mipsel, mipselsp, wasm, wasmsp, qemu-armv7m).

### Added

#### New `release.yml` workflow — automated GitHub Releases for natmod

Pushing a `v*` tag now builds every natmod arch (by calling `natmod.yml` as a reusable
workflow via its new `workflow_call` trigger, instead of duplicating the 10-arch matrix)
and publishes a GitHub Release with:

- One `tiny_bclibc_<arch>.native.mpy` asset per architecture.
- A `package.json` that `mip`/`mpremote mip install` can install directly, using the
  optional per-entry native-code compatibility tag schema proposed upstream
  ([micropython/micropython#19532](https://github.com/micropython/micropython/pull/19532),
  [micropython/micropython-lib#1144](https://github.com/micropython/micropython-lib/pull/1144)):
  `["tiny_bclibc.mpy", "<asset url>", <tag>]` per arch, so a given board only pulls the
  variant that matches it.

`tools/build_release_assets.py` reads each built `.mpy`'s own on-disk header (version,
sub-version, arch, and — if present — the RISC-V extension-flags vuint) to compute that
tag directly, mirroring the exact validation `mp_raw_code_load()` does in
`py/persistentcode.c` — no dependency on build-directory naming, and no running
MicroPython interpreter needed. Standalone script, stdlib only.

The assembled assets + `package.json` are also uploaded as a `tiny-bclibc-release-<tag>`
workflow artifact, independent of whether the GitHub Release itself gets created.

#### `usermod/` — RP2040 emulator testing via rp2040js

CI now runs `test_bclibc.py` on the actual RP2040 firmware (single-precision) in the
[wokwi/rp2040js](https://github.com/wokwi/rp2040js) JavaScript emulator — no physical
hardware required.

- `usermod/manifest_test.py`: CI-only frozen manifest.  Extends `manifest.py` with
  `tests/test_bclibc.py` so that `import test_bclibc` works from the REPL.  Release
  firmware (`rp2040_sp`, `rp2040_dp`) is unaffected.
- `usermod/Makefile` `rp2040test` target: builds RP2040 single-precision firmware with
  `manifest_test.py` into `build/rp2040_sp_test/firmware.uf2`.  Separate `BUILD` dir
  keeps release and test artifacts independent.
- `usermod/ci/micropython-run.ts`: rp2040js test runner.  Options: `--image <uf2>`,
  `--exec <python>` (single-line injection), `--run <file>` (rate-limited file send via
  `exec("""...""")`), `--expect-text <text>` (exit 0 on match), `--timeout <sec>`.
  Exits 1 if the captured output contains `"FAILED"` (matches `"N test(s) FAILED"` from
  the test suite).
- `.github/workflows/usermod.yml` `build-rp2040` job (renamed to "build + test"):
  added `make rp2040test`, rp2040js clone + patch step, and test step:
  `npx tsx demo/micropython-run.ts --exec "import test_bclibc" --timeout 120`.

#### `usermod/` — WebAssembly target (`wasm` / `wasmsp`)

- New `wasm` / `wasmsp` Makefile targets build MicroPython `ports/webassembly` with `USER_C_MODULES` + `FROZEN_MANIFEST` baked in via Emscripten.
- Runs entirely inside Docker (`emscripten/emsdk:latest`); no Emscripten toolchain required on the host.
- Outputs `micropython.mjs` + `micropython.wasm` in `usermod/build/wasm_{dp,sp}/`.
- `node` tests execute inside the container immediately after the build (same pattern as `qemu-armv7m`).
- `usermod/Dockerfile.webassembly`: `emscripten/emsdk:latest` base image (`git` + `python3` added on top).
- `.github/workflows/usermod.yml` `build-test-wasm` job: clones MicroPython with `lib/micropython-lib`, builds `wasm` + `wasmsp` via Docker, uploads `micropython.mjs` + `micropython.wasm` for both precisions as the `tiny-bclibc-usermod-wasm` artifact.

### Changed

####
- Pin `bclibc` to `v1.1.7`

#### `.github/` — `fetch-micropython` and `clone-micropython` composite actions

Repeated inline steps extracted into reusable composite actions:

- `.github/actions/fetch-micropython/action.yml` — downloads and extracts a MicroPython release tarball, exports `MPY_DIR` into `$GITHUB_ENV`. Input: `mpy_tag`. Replaced 9 identical inline steps across `natmod.yml` (4) and `usermod.yml` (5).
- `.github/actions/clone-micropython/action.yml` — shallow-clones MicroPython and initialises the specified submodules, exports `MPY_DIR`. Inputs: `mpy_tag`, `submodules` (space-separated list), `pico_sdk_submodules` (`'true'` to also run `git -C lib/pico-sdk submodule update --init`). Replaced 3 clone variants in `usermod.yml`.

#### `usermod/` — x86, armhf, armv7m builds moved inside Docker

All targets that require standalone libffi (`autoreconf` + `deplibs`) or a bare-metal
toolchain are now fully self-contained inside pinned Ubuntu 22.04 Docker images.
This eliminates `autotools` version sensitivity (Ubuntu 24.04+ breaks libffi's
`configure.ac` from MicroPython v1.28) and removes all host-side toolchain requirements
beyond Docker itself.

| Target                | Dockerfile          | What runs inside                                  |
| --------------------- | ------------------- | ------------------------------------------------- |
| `x86` / `x86sp`       | `Dockerfile.x86`    | mpy-cross, autoreconf, deplibs, main build        |
| `armhf` / `armhfsp`   | `Dockerfile.armhf`  | mpy-cross, autoreconf, deplibs, main build, strip |
| `qemu-armv7m`         | `Dockerfile.armv7m` | mpy-cross, firmware build, QEMU test              |
| `mipsel` / `mipselsp` | `Dockerfile.mipsel` | mpy-cross, submodules, deplibs, main build, strip |

- `usermod/Dockerfile.x86`: Ubuntu 22.04 + `gcc-multilib g++-multilib` + autotools.
- `usermod/Dockerfile.armhf`: Ubuntu 22.04 + `gcc-arm-linux-gnueabihf` + autotools.
- `usermod/Dockerfile.armv7m`: Ubuntu 22.04 + `gcc-arm-none-eabi libnewlib-arm-none-eabi qemu-system-arm python3-serial`.
- New `make qemu-armv7m` target: runs the full Cortex-M3 build **and** test inside Docker via `usermod/ci/run_qemu.py`.
- `apt-deps` Makefile target removed (superseded by Docker).
- `.github/workflows/usermod.yml`:
  - `build-test-x86`: removed `Install deps` and `Build mpy-cross` steps; single `make x86 / make x86sp` step.
  - `build-test-armhf`: runner changed `ubuntu-22.04` → `ubuntu-26.04-arm`; removed `Install cross-compiler`, `Build mpy-cross`, `Build standalone libffi` steps; build step is now `make armhf`; only `Install QEMU` + test remain on the host.
  - `build-test-qemu-armv7m`: runner changed `ubuntu-latest` → `ubuntu-26.04-arm`; all 5 steps (toolchain install, mpy-cross, version header, firmware build, test) replaced with a single `make qemu-armv7m`.

#### `usermod/Makefile` — mipsel builds inside Docker
- `mipsel` / `mipselsp` targets now run inside a Docker container (Ubuntu 22.04 + `gcc-mipsel-linux-gnu`) instead of requiring the toolchain on the host. Docker image is built automatically on first run from `usermod/Dockerfile.mipsel` and reused on subsequent builds.
- `usermod/Dockerfile.mipsel`: Ubuntu 22.04, `libtool-bin` included for `autoreconf`/`deplibs`; no host toolchain install needed for mipsel.
- Build sequence inside container: `mpy-cross` → `submodules` → `deplibs` → main build. Output lands on the host at `usermod/build/mipsel_{dp,sp}/micropython` via Docker volume mount.
- `.github/workflows/usermod.yml` `build-mipsel` job simplified: toolchain install, mpy-cross, and deplibs steps removed; replaced with a single `make mipsel MPY_DIR=...` step.

---

### Added (initial extraction from bclibc)

#### `usermod/` — MicroPython USER_C_MODULE (baked-in firmware module)

A second integration mode alongside natmod: `tiny_bclibc` compiled directly into the
MicroPython firmware via `USER_C_MODULES`. No `.mpy` file to deploy — the module is
available as a built-in at every boot.

- `usermod/Makefile`: cross-compile targets for all supported platforms:

  | Target                  | Precision       | Host/cross              | Notes                               |
  | ----------------------- | --------------- | ----------------------- | ----------------------------------- |
  | `x64` / `x64sp`         | double / single | native x64              | unix port, dynamic                  |
  | `x86` / `x86sp`         | double / single | 32-bit                  | unix port, standalone static        |
  | `aarch64` / `aarch64sp` | double / single | `aarch64-linux-gnu-`    | unix port, standalone static        |
  | `armhf` / `armhfsp`     | double / single | `arm-linux-gnueabihf-`  | unix port, standalone static        |
  | `mipsel` / `mipselsp`   | double / single | `mipsel-linux-gnu-`     | unix port, coverage variant, static |
  | `rp2040`                | single          | cmake (`arm-none-eabi`) | RP2040 firmware                     |
  | `rp2040dp`              | double          | cmake (`arm-none-eabi`) | RP2040 firmware, DP FPU             |

  Build output: `usermod/build/<target>/micropython` (unix) or
  `$MPY_DIR/ports/rp2/build-RPI_PICO/firmware.{elf,uf2}` (rp2040).

- `usermod/micropython.mk`: `USER_C_MODULES` descriptor for make-based
  ports (unix, qemu, stm32, …). Points `MAKE_MODULES` to `` so py.mk
  finds `usermod/micropython.mk`. Precision via `TINY_BCLIBC_PRECISION=single|double`.

- `usermod/micropython.cmake`: `USER_C_MODULES` descriptor for cmake-based
  ports (rp2, esp32). Generates `generated/bclibc_mp/version.h` at cmake configure time if
  not already present. Precision via `TINY_BCLIBC_DOUBLE_PRECISION=1`.

- `usermod/manifest.py`: freezes `tiny_bclibc.py` into the firmware. For
  embedded ports (rp2, qemu) also includes the board's default manifest
  (`$(PORT_DIR)/boards/manifest.py`) so that `_boot.py` and the filesystem mount code are
  preserved; the include is silently skipped for unix port builds where it doesn't exist.

- `usermod/ci/run_qemu.py`: QEMU pty test runner for usermod firmware.
  Unlike the natmod variant, no `.mpy` injection is needed — `_tiny_bclibc` is a built-in
  and `tiny_bclibc.py` is frozen, so the runner just sends `test_bclibc.py` directly to
  the QEMU UART via `pyboard`.

#### `.github/workflows/usermod.yml` — CI for usermod builds

  | Job                      | Runner             | Approach                                                       |
  | ------------------------ | ------------------ | -------------------------------------------------------------- |
  | `build-armhf`            | ubuntu-latest      | Cross-compile, `MICROPY_STANDALONE=1 -static`, artifact upload |
  | `test-armhf`             | ubuntu-latest      | Download artifact, run under `qemu-arm`                        |
  | `build-mipsel`           | ubuntu-latest      | Cross-compile (coverage variant), static, artifact upload      |
  | `test-mipsel`            | ubuntu-latest      | Download artifact, run under `qemu-mipsel`                     |
  | `build-test-aarch64`     | ubuntu-24.04-arm64 | Native build + test + artifact upload                          |
  | `build-test-qemu-armv7m` | ubuntu-latest      | Build MPS2_AN385 QEMU firmware + test via `run_qemu.py`        |

  `workflow_dispatch` input `mpy_tag` to test against any MicroPython release.

#### `ffimod/` — standalone MicroPython FFI module
- `ffimod/_tiny_bclibc.py`: drop-in replacement for `tiny_bclibc` on unix MicroPython (x64 / aarch64), backed by `libtiny_bclibc.so` via the built-in `ffi` module — no native `.mpy` required
  - Same public API as the natmod (`Shot`, `Request`, `Wind`, `Config`, `integrate`, `integrate_stream`, `find_zero_angle`, `find_apex`, `find_max_range`, all constants)
  - Selects `float` or `double` C struct layout at runtime via `TINY_BCLIBC_PRECISION=single|double`
  - `.so` path overridable via `TINY_BCLIBC_SO` env var; default resolves relative to the module file
  - 64-bit only (`struct.calcsize("P") != 8` guard; 32-bit pointer layout is not supported)
- `ffimod/uctypes.py`, `ffi.py`: CPython shims for MicroPython's built-in `uctypes` and `ffi` modules — allow running `ffimod/_tiny_bclibc.py` under CPython without changes
- `tests/test_ffi.py`: injects `tiny_bclibc_mp_ffi` as `sys.modules["tiny_bclibc"]` and executes the full `tests/test_bclibc.py` suite against the FFI backend; runs under both CPython and MicroPython

#### `tiny_bclibc_integrate_stream` — zero-allocation streaming integration
- New public API: `tiny_bclibc_integrate_stream(props, req, cb, cb_ctx, out_total, out_reason)`
  - Calls a C callback `tiny_bclibc_StreamCb` once per filtered output point instead of writing to a heap buffer
  - Callback returns `TINY_BCLIBC_TERM_HANDLER_STOP` (or any non-zero) to abort integration early
  - No intermediate `TrajectoryData` buffer allocated — suitable for RAM-constrained MCUs
  - Shares 100 % of the filtering logic with `tiny_bclibc_integrate` via the existing `tiny_bclibc__integrate_on_step` path; no code duplication
- New public typedef: `tiny_bclibc_StreamCb` — `int32_t (*)(const TINY_BCLIBC_TrajectoryData *, void *)`
- **natmod**: `tiny_bclibc.integrate_stream(shot_buf, req_buf, callback)` — Python callable receives one 16-tuple per point; return truthy to stop; returns `(total_count, stop_reason)`
- `test_bclibc.py`, `examples/tiny_bclibc_natmod_test_2core.py`: tests for both collect-all and early-stop cases

#### `MPY_DIR` default and documentation
- `natmod/Makefile`: `MPY_DIR ?= micropython` — documents the local-symlink convention
- `README.md`: updated MicroPython source setup section to use `git clone / git checkout v1.28.0` instead of a tarball download

#### Drag tables extracted to separate header
- `src/drag_tables.h`: G1 and G7 built-in drag tables extracted from `bclibc_mp.c` into a standalone header with include guard

### Fixed

- `src/tiny_bclibc_mp.c`: added `_RAISE_BCLIBC_ERROR` compatibility macro.
  `dynruntime.h` (natmod) defines `mp_raise_msg(type, const char *)` while the standard
  runtime (usermod) takes `mp_rom_error_text_t`; the macro dispatches to
  `mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%s"), msg)` in usermod mode.
- `src/tiny_bclibc_mp.c`: removed explicit `(double)` cast from
  `mp_obj_new_float()` calls. On single-precision builds `mp_float_t = float`; passing a
  `double` triggered `-Werror=float-conversion` on armv7m (QEMU MPS2_AN385 build).
- `usermod/micropython.cmake`: fixed include path for `version.h`.
  Was `-I${_USERMOD_DIR}/generated` — caused a double `generated/generated/bclibc_mp/version.h`
  lookup. Corrected to `-I${_USERMOD_DIR}` to match `micropython.mk` behaviour.
- `natmod/Makefile`: added `vpath %.c $(SRC_DIR)` so object files land in
  `$(BUILD)/tiny_bclibc_mp.o` (arch-specific) instead of the shared
  `$(BUILD)/src/tiny_bclibc_mp.o`, which caused "incompatible arch" link errors when
  building x64 after x86 (or vice versa).
- `natmod/Makefile`: each unix-port target now passes an absolute
  `BUILD=<path>/<target>` so output directories are isolated (`build/x64/`,
  `build/x86/`, …) instead of all sharing `ports/unix/build-standard/`.

### Changed

- `src/tiny_bclibc.py` refactored as a thin zero-copy wrapper: `Shot`, `Request`, `Wind`, `Config` constructors return namedtuples (`_Shot(buf, s, holder)`, `_Request(buf, s, traj)`) backed by `uctypes` structs; field access goes directly through `._s` without copying
- `natmod/ci/run_qemu.py` now injects both `_tiny_bclibc.mpy` (native) and `tiny_bclibc.mpy` (bytecode wrapper) from RAM via a custom dual-VFS, so QEMU tests run without filesystem access on the emulated target
- `natmod/Makefile` exposes named targets (`x64`, `x64sp`, `x86`, `x86sp`, `rp2040`, `armv7m`, `rp2350`, `stm32f4`, `stm32h7`, `stm32h7dp`, `esp32`, `esp32s3`, `esp32c3`, `rv64`) in addition to raw `ARCH=…` variables; output artifacts placed in `build/<arch>_<sp|dp>/`
- `.github/workflows/natmod.yml`: build steps use named Makefile targets; artifact names follow the `tiny-bclibc-<arch>_<sp|dp>` scheme

## [1.1.3] - 2026-06-22

### Fixed
- `tiny_bclibc`: `TINY_BCLIBC_FAST_ZERO_FIND` returned wrong zero angle (~0.078° instead of ~0.143° for a 300 m zero).
  Root cause: `acc = 0.01` (a height tolerance in feet) was also used for the Ridder's angle-bracket
  convergence checks (`|next_angle − mid_angle|` and `|high_angle − low_angle|`).  With `acc = 0.01 rad =
  0.573°`, the bracket triggered premature convergence before the true zero angle (~0.0025 rad) was reached.
  Fix: introduce a separate `angle_tol = 1e-5 rad` for the angle-difference checks; `acc` now governs only
  height-error convergence (`|f_mid|`, `|f_next|`) as intended.
- `bclibc` (C++ engine): same units mismatch in `find_zero_angle` — `cZeroFindingAccuracy` (height in ft) was
  used for Ridder's angle-bracket convergence.  Introduced `kRiddersAngleTol = 1e-5 rad` to decouple them.
  No observable regression at the default accuracy (`0.001`), but protects against incorrect results if a
  larger accuracy value is supplied.
- `test_bclibc.py` now asserts `find_zero_angle` returns within 1e-4 rad of the reference value
  (0.002502 rad = 0.1434° for G7 BC=0.310, 168 gr, 2750 fps, 1.5 in sight, 300 m zero).
  The test exits with a non-zero code when any assertion fails, making CI catch value regressions.

### Added

#### Experimental status
- `tiny_bclibc` (C99 engine) and this repository and `tiny_bclibc` are now explicitly marked **experimental**
  in all `README.md` files (`tiny_bclibc/README.md`, `README.md`, root
  `README.md`). APIs, binary layout, and build system may change without notice until
  the features are stabilised.

#### Float32 vs Float64 precision comparison (natmod)
- Added `precision_run.py` (MicroPython worker) and `precision_compare.py` (CPython runner)
  to `` for measuring accumulated trajectory deviation between the
  `float32` (`-DTINY_BCLIBC_USE_FLOAT`) and `float64` natmod builds.
- Test conditions: G7, BC=0.310, 168 gr, mv=2750 fps, T=15°C, P=1013.25 hPa, RH=0.5,
  0–3000 m, output step=25 m (120 sample points), MicroPython v1.26 unix x64.
  `range_step_ft` is the output sampling step only; internal RK4 sub-step is controlled
  independently by `step_multiplier` (default 0.5).
- Results (f32 − f64, double as reference):
  - Max vertical drop deviation: **0.108 cm** at 2975 m
  - Max velocity deviation: **0.0015 fps** (0.0005 m/s)
  - Max Mach deviation: **1.32 × 10⁻⁶**
  - `find_zero_angle` (300 m zero): **5 × 10⁻¹⁰ rad** (< 0.001 mrad)
  - Float32 is sufficient for all supported MCU targets over distances up to 3000 m.
- Documentation with full methodology added to `README.md`,
  `tiny_bclibc/README.md`, and root `README.md`.

#### `tiny_bclibc` — Pure C99 ballistics engine
- New `tiny_bclibc/` subtree: header-only C99 port of the ballistics engine
  - `real_t` = `double` by default; `float` with `-DTINY_BCLIBC_USE_FLOAT`
  - Three usage modes: header-only (`static inline`), shared library, static library via single TU `src/tiny_bclibc_impl.c`
  - Public API: `tiny_bclibc_build_shot_props`, `tiny_bclibc_integrate`, `tiny_bclibc_integrate_at`, `tiny_bclibc_find_zero_angle`, `tiny_bclibc_find_apex`, `tiny_bclibc_find_max_range`, `tiny_bclibc_last_error`
  - CIPM-2007 atmosphere, PCHIP drag curves, Coriolis, spin drift, Ridder zero-finding, RK4 integration
  - Bare-metal / RTOS compatible: `TINY_BCLIBC_NO_THREAD_LOCAL`, `TINY_BCLIBC_NO_ERR_BUF`
  - CMake package with `tiny_bclibc::headers` / `tiny_bclibc::shared` / `tiny_bclibc::static` targets
  - Identity test suite (`tests/test_identity.cpp`) verifying numerical agreement with the C++ engine

#### `natmod/` — MicroPython native module
- New `` subtree: `.mpy` native module wrapping `tiny_bclibc`
  - Supports 11 architectures: x64, x86, armv6m, armv7m, armv7emsp, armv7emdp, xtensa, xtensawin, rv32imc, rv64imc (single and double precision variants)
  - Bundled math: `libm_dbl` (musl-derived, x64/x86 double), fdlibm (x64/x86 single, RISC-V); ARM/Xtensa uses newlib via `LINK_RUNTIME`
  - `math_shim.c`: `sincos`/`sincosf` shim for GCC `-O2` merge optimisation
  - `mem_shim.c`: `memset`/`memcpy` shim for bare-metal targets
  - `math_shadow/math.h`: intercepts glibc `<math.h>` to prevent `__sin`/`__cos` signature conflict with musl libm_dbl
  - `tiny_bclibc_types.py`: `Shot`, `Wind`, `Config`, `Request` data classes with `pack()`/`unpack()`
  - `test_bclibc.py`: full test suite (integrate, find_zero_angle, find_apex, integrate_at, RAM test)
  - `tests/test_ffi.py`: mirror test suite using MicroPython `ffi` module against `libtiny_bclibc.so` — works on any unix port architecture (aarch64, mipsel, …) without a native module
  - `ci/run_qemu.py`: QEMU pty bridge for running natmod tests on emulated MCU targets; supports `--machine` and `--qemu-extra` for any QEMU ARM board
- CI workflow `.github/workflows/natmod.yml`:
  - Builds all arch/precision matrix in parallel
  - Tests on x64 and x86 unix port (both precisions)
  - Tests on QEMU Cortex-M3 (`MPS2_AN385` / armv7m)
  - `workflow_dispatch` trigger with `mpy_tag` input to test against any MicroPython release
- `TINY_BCLIBC_FAST_ZERO_FIND` compile-time flag for `find_zero_angle` on soft-float MCUs (Cortex-M0+, RISC-V without FPU):
  - GSS bracket search uses 8× coarser RK4 step — reduces steps per trajectory ~8×
  - GSS convergence threshold relaxed to `1e-2 rad` (~13 iterations vs ~25) — halves trajectory count
  - Ridder's height-error tolerance `acc` relaxed to `0.01 ft` (3 mm) — within `float` precision floor; angle-bracket convergence uses a separate `1e-5 rad` constant, unchanged
  - Final angle is computed by Ridder's at full `calc_step`; output accuracy is unchanged
  - Enabled automatically by natmod `Makefile` when `USE_FLOAT=1`; independent of `TINY_BCLIBC_USE_FLOAT`
- `natmod/RISC-V_picolibc.md`: documents two `mpy_ld.py` bugs triggered by picolibc on RISC-V and the patch in `natmod/patches/micropython/mpy_ld_srodata.patch`
- `src/sincosf_shim.md`: documents why `src/math_shim.c` is compiled only for x64/x86

### Changed
- `README.md`: added repository structure overview; sections for `tiny_bclibc` and the MicroPython module
- Updated `Makefile`, `CMakeLists`, `build-libs` to be consistent and better structured
- natmod `math_shim.c` (`sincosf` shim) removed from RISC-V build — GCC does not generate `sincosf` calls on ARM/RISC-V with the flags used; saves 68 B of flash
- natmod armv6m QEMU test (`MICROBIT` board) removed — MICROBIT firmware does not support loading native `.mpy` for Cortex-M0; build verification in the `build` job is sufficient


[Unreleased]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.8...HEAD
[2.0.0-beta.8]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.7...v2.0.0-beta.8
[2.0.0-beta.7]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.6...v2.0.0-beta.7
[2.0.0-beta.6]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.5...v2.0.0-beta.6
[2.0.0-beta.5]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.4...v2.0.0-beta.5
[2.0.0-beta.4]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.3...v2.0.0-beta.4
[2.0.0-beta.3]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.2...v2.0.0-beta.3
[2.0.0-beta.2]: https://github.com/ballistics-lab/micropython-bclibc/compare/v2.0.0-beta.1...v2.0.0-beta.2
[2.0.0-beta.1]: https://github.com/ballistics-lab/micropython-bclibc/compare/v1.2.3...v2.0.0-beta.1
[1.2.3]: https://github.com/ballistics-lab/micropython-bclibc/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/ballistics-lab/micropython-bclibc/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/ballistics-lab/micropython-bclibc/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/ballistics-lab/micropython-bclibc/compare/v1.1.3...v1.2.0
[1.1.3]: https://github.com/ballistics-lab/bclibc/compare/v1.1.2...v1.1.3
