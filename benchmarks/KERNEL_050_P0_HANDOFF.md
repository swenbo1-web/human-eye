# M3 BVH 050-P0 Handoff (`codex/m3-bvh-p0-main-base-050`)

- **Branch**: `codex/m3-bvh-p0-main-base-050`
- **Freeze Tag**: `freeze/m3-bvh-050-p0-main-base`
- **Base Commit (`origin/main`)**: `a566bb5b3b023cc4cea5188fc498f74fb6e04258` (`9.7.2+k049final`)
- **Runtime Identity (`runtime_source_sha256`)**: `589f9fdc068fcf1607caba4dbf4acc7e9122be4ee44852548fc2a03b38828288` (`147` runtime files — zero added runtime files)
- **Verdict**: `P0_READY_FOR_MAIN_REVIEW`

## Changed Files Relative to `origin/main`

1. [`human_eye_plugin/surface_geometry.py`](file:///e:/bvh/human_eye_plugin/surface_geometry.py) — `042-P0/P1` exact fast SAH build pipeline (`_build_sah_bvh` `n>=512` histogram/partition + `_bvh_from_flat_bounds`), keeping `k049final`'s `classify_closed_solids` `_use_032_surface` fallback intact.
2. [`human_eye_plugin/surface_proximity.py`](file:///e:/bvh/human_eye_plugin/surface_proximity.py) — `042-P2` exact dyadic `_integer_frame` + `044-R1` Path-A-only repairs (`R1-05` `_CacheBuildBudget.checkpoint` forwarding + chunked checkpoints, `R1-06` `_CREDIT_ATTEMPT_OBSERVER`, `fast_ints` AABB/plane fast paths, closure-free `_FastWitnessProjection`), keeping `k049final`'s `contained_zero_fifo`, `_use_032_surface`, `measure_surface_proximity`, and `measure_spatial_relation` contracts 100% intact.
3. [`.gitignore`](file:///e:/bvh/.gitignore) + self-contained qualification artifacts (`run_kernel_050_p0_main_base.py`, `test_kernel_050_p0_main_base.py`, `KERNEL_050_P0_RESULTS.json`, `KERNEL_050_P0_REVIEW.md`, `KERNEL_050_P0_HANDOFF.md`).

## Next Step After Integrating P0

Once `codex/m3-bvh-p0-main-base-050` is reviewed and integrated into `main`:
- **P1**: Branch off the new `main` to wire [`surface_batch_preproof.py`](file:///e:/bvh/benchmarks/KERNEL_045_HANDOFF.md) (`B3_TARGET_MEMO_AXIS`) + `CUTOFF_SETTLED_PROJECTION` into `task_query.py::surface_nearest_result`.
- **P3**: Investigate $O(1)$ `prev_axis` pruning on `oblique 129×129` so medium/large meshes (`G508` 500F, `HighRes_1536F`) can safely return to the fast R3 path without falling back to slow `032`.
