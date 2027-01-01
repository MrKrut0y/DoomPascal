# CPU Preview 2 for issue #20

This Windows build adds F16C fallback for AVX-only processors such as the Core i7-2600. It handles VEX-encoded VCVTPS2PH and VCVTPH2PS with XMM and YMM inputs or outputs. The original issue report contained `c4 e3 79 1d c0 00` (an in-place VCVTPS2PH). The CPU test includes those exact bytes.

Extract the ZIP into a separate folder. Open **DoomPascal.exe**, check the **CPU Preview 2** title and click **Run CPU test**. The expected result is **12/12 PASS**. Keep **CPU fallback · Auto** enabled on AVX-only systems. After a launch, use **Save report**. The archive's `cpu.json` includes `emulated_vcvtps2ph` and `emulated_vcvtph2ps` for the game session. The standalone CPU test does not increment either game counter.

The emulator leaves unmasked SIMD exceptions to the normal Windows exception path. Memory destinations must fit within a single committed read/write region. It never changes page protections. Automatic selection on AVX2 systems and the Linux build are unchanged.

The standalone tests use a Windows exception marker on hardware with F16C. The separate `tests/f16c_values.cpp` comparison against hardware covered all 65,536 half inputs, rounding modes, NaNs, denormals and status flags. All 2,590,272 value and flag comparisons matched. A successful test does not establish that the game will start on the i7-2600.

## Previous CPU Preview

Local Windows experiment based on 0.6.3 Beta, commit `30082c2`. The automatic CPU selection is unchanged. An AVX2 machine takes the normal hardware path. Use the same game build and graphics settings for both runs and save each report before the next run.

The first unsupported instruction still raises a Windows exception. Subsequent validated instructions in a cached chain can use a precompiled AVX1 kernel for two to eight packed 128-bit VFMADD operations. Consecutive data operands on one page can share a checked read. The kernel retains no operand values between calls. It falls back to precise arithmetic for special cases. The emulator can also continue past register-only VMINPS, VMAXPS, VSQRTPS and VDIVPS. No executable patching or runtime code generation is used.

## Local measurements

Run `python tests/bench_preview.py` from this checkout with CPU Lab 10 in the sibling directory `cpu-lab10`. The benchmark uses real Windows exceptions with test markers on a laptop with hardware FMA3. It alternates versions and discards the first two pairs. Times below are medians of ten runs in microseconds per chain. Each run uses 20,000 chains.

| Synthetic sequence | Lab 10 | Preview | Exceptions before → after |
|---|---:|---:|---:|
| Four register FMAs | 1.2704 | 1.2448 | 20,000 → 20,000 |
| Five FMAs with two adjacent loads | 1.7125 | 1.5867 | 20,000 → 20,000 |
| Five FMAs separated by VMAXPS | 3.1373 | 1.7896 | 40,000 → 20,000 |

The register-only difference is small compared with run-to-run variation. The last case intentionally uses a newly supported instruction. Its frequency in the game is unknown. These measurements do not predict frame rate on the i5-3470.

The preview passed 50,000 comparisons of three complete YMM registers and MXCSR against hardware. A distinct regression test in `tests/block_bounds.cpp` exercises failed reads, page boundaries and rounding modes. The old implementation set an extra denormal flag in an invalid infinity operation. The preview corrects this.

## What to check on the i5

Compare the same section at the start of the level, using the same camera and settings. Check the report for `exception_calls` per active second, frame pacing, available memory, `unsupported` and `missing_context_or_operand`. The three new fields are sampled counts, not session totals.

- `sampled_block_fma` counts FMA operations handled inside a compiled block, including exact fallback lanes.
- `sampled_saved_reads` counts separate operand reads saved by combining adjacent operands.
- `sampled_new_fma_links` counts cached FMA links across one or more newly supported register operations.
