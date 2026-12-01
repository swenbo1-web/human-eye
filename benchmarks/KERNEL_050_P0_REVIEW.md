# M3 BVH 050-P0 Review (`042-P2 + 044-R1 Path A` atop `origin/main`)

- **Branch**: `codex/m3-bvh-p0-main-base-050`
- **Base Commit (`origin/main`)**: `a566bb5b3b023cc4cea5188fc498f74fb6e04258` (`9.7.2+k049final`)
- **Runtime Identity (`runtime_source_sha256`)**: `589f9fdc068fcf1607caba4dbf4acc7e9122be4ee44852548fc2a03b38828288` (`147` files — unchanged file count vs `origin/main`)
- **Baseline Runtime Identity (`MAIN_049`)**: `f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775` (`147` files)
- **Modified Runtime Files (ONLY 2)**:
  - [`human_eye_plugin/surface_geometry.py`](file:///e:/bvh/human_eye_plugin/surface_geometry.py) (`192a52d04a38c427552d18ac6394db695b82474e8e68108baad0503ce274849b`)
  - [`human_eye_plugin/surface_proximity.py`](file:///e:/bvh/human_eye_plugin/surface_proximity.py) (`8db886106b111c4f4ca5825b706c4ac7ecf32849b50511768e1620e41239f30c`)
- **Preserved Zero-Edit Host Modules**: `_surface_geometry_032.py`, `_surface_proximity_032.py`, `task_query.py`, `surface_scan.py`, `source_region.py`, `runtime_identity.py`, all `verification/` files. No Path B cutoff/batch APIs introduced.
- **Full Results JSON**: [KERNEL_050_P0_RESULTS.json](file:///e:/bvh/benchmarks/KERNEL_050_P0_RESULTS.json)

## 1. Verdict & Scope

- **Verdict**: **`P0_READY_FOR_MAIN_REVIEW`**
- **`guard_regressions`**: `[]`
- **Exact Parity**: **`172/172`** checks passed (`_surface_sig`, full `work` dictionaries, and `solver_path` `'r3'` / `'032'` routing identical vs frozen `origin/main`).

## 2. Integrated Improvements vs `k049final` Guarantees

| Component | Source | Preserved `k049final` Contracts |
| :--- | :--- | :--- |
| Fast SAH BVH build pipeline (`P0/P1`: contiguous flat bounds, `n >= 512` fused histogram/partition, sorted 3-axis sweep) | `freeze/m3-bvh-042-p2-arm-k` | `classify_closed_solids` `_use_032_surface` fallback & `'032'` / `'r3'` `solver_path` tagging preserved identically |
| Common-exponent dyadic frame & admission prep (`P2`: `_integer_frame` integer-bit fast path, compact index mapping) | `freeze/m3-bvh-042-p2-arm-k` | `contained_zero_fifo` & `secondary = 0 if contained_zero_fifo and key == 0 else cdist` in `_nearest_tree` preserved verbatim |
| `R1-05` cancellation forwarding (`_CacheBuildBudget.checkpoint` -> `_build_sah_bvh` `n >= 512`, chunked frame/flat_bounds/pending_drain checkpoints) | `freeze/m3-bvh-044-r1` | Zero extra work ledger units; identical `MAX_WORK_UNITS`, `MAX_NARROW_PHASE_PAIRS`, and `measure_surface_proximity` signature |
| `R1-06` inline credit observer (`_CREDIT_ATTEMPT_OBSERVER`), `fast_ints` AABB/plane fast bounds, closure-free `_FastWitnessProjection` | `freeze/m3-bvh-044-r1` | Exact prefix non-negativity invariant enforced under normal & cancelled execution |

## 3. 30-Repeat Paired Performance vs Frozen `origin/main` (`MAIN_049`)

| Workload | Variant | Solver Path | `MAIN_049` Median | `P0_050` Median | Paired Median Reduction | Faster Slots |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `G60Like_12Obj_Nearest_11pairs` | `tuple_uncached` | `r3` | `57.32 ms` | **`50.78 ms`** | **`+12.69%`** | `27/30` |
| `G60Like_12Obj_Nearest_11pairs` | `ndarray_uncached` | `r3` | `56.34 ms` | **`49.35 ms`** | **`+12.21%`** | `25/30` |
| `G60Like_12Obj_Nearest_11pairs` | `tuple_cached` | `r3` | `50.67 ms` | **`47.06 ms`** | **`+7.08%`** | `30/30` |
| `G60Like_12Obj_Scan_66pairs` | `tuple_uncached` | `r3` | `358.51 ms` | **`315.43 ms`** | **`+12.40%`** | `30/30` |
| `G60Like_12Obj_Scan_66pairs` | `ndarray_uncached` | `r3` | `360.57 ms` | **`315.71 ms`** | **`+12.10%`** | `28/30` |
| `G60Like_12Obj_Scan_66pairs` | `tuple_cached` | `r3` | `256.79 ms` | **`242.63 ms`** | **`+5.65%`** | `26/30` |
| `Tilted_90x90_R3` | `tuple_uncached` | `r3` | `34.98 ms` | **`29.32 ms`** | **`+16.33%`** | `30/30` |
| `Tilted_90x90_R3` | `ndarray_uncached` | `r3` | `35.19 ms` | **`29.45 ms`** | **`+16.42%`** | `30/30` |
| `Tilted_90x90_R3` | `tuple_cached_warm` | `r3` | `32.09 ms` | **`26.91 ms`** | **`+16.21%`** | `30/30` |
| `Asymmetric_520x10_R3` (`n>=512`) | `tuple_uncached` | `r3` | `46.44 ms` | **`39.45 ms`** | **`+15.14%`** | `30/30` |
| `Asymmetric_520x10_R3` (`n>=512`) | `ndarray_uncached` | `r3` | `46.61 ms` | **`39.55 ms`** | **`+15.28%`** | `30/30` |
| `Asymmetric_520x10_R3` (`n>=512`) | `tuple_cached_warm` | `r3` | `34.35 ms` | **`29.25 ms`** | **`+14.76%`** | `30/30` |
| `Sheet_Parallel_72F_5um_R3` | `tuple_uncached` | `r3` | `3.04 ms` | **`2.53 ms`** | **`+16.47%`** | `30/30` |
| `Sheet_Parallel_72F_5um_R3` | `ndarray_uncached` | `r3` | `3.09 ms` | **`2.57 ms`** | **`+16.58%`** | `28/30` |
| `Sheet_Parallel_72F_5um_R3` | `tuple_cached_warm` | `r3` | `1.49 ms` | **`1.48 ms`** | `+0.27%` | `18/30` |
| `Contained_192x12_YanyiteLike_R3` | `tuple_uncached` | `r3` | `8.12 ms` | **`7.15 ms`** | **`+11.86%`** | `30/30` |
| `Contained_192x12_YanyiteLike_R3` | `ndarray_uncached` | `r3` | `8.17 ms` | **`7.20 ms`** | **`+11.82%`** | `30/30` |
| `Contained_192x12_YanyiteLike_R3` | `tuple_cached_warm` | `r3` | `4.81 ms` | `4.88 ms` | `-1.39%` (`+0.07ms`) | `12/30` |
| `HighRes_512F_032_FallbackGuard` | `tuple_uncached` | `032` | `2132.44 ms` | `2133.26 ms` | `-0.47%` | `11/30` |
| `Tilted_162x162_032_FallbackGuard` | `tuple_uncached` | `032` | `146.72 ms` | `146.28 ms` | `+0.22%` | `19/30` |

## 4. Independent Subprocess OS Memory Probes

| Workload | `MAIN_049` Peak WS / `tracemalloc` | `P0_050` Peak WS / `tracemalloc` |
| :--- | :--- | :--- |
| `G60Like_12Obj_Scan_66pairs` (`cac=0`) | `69.07 MiB` / `441.5 KB` | **`64.84 MiB`** / `447.3 KB` |
| `G60Like_12Obj_Scan_66pairs` (`cac=1`) | `68.87 MiB` / `2094.9 KB` | **`65.54 MiB`** / `2094.9 KB` |
| `Asymmetric_520x10_R3` (`cac=0`) | `68.29 MiB` / `1599.1 KB` | **`65.00 MiB`** / **`1571.1 KB`** |
| `Contained_192x12_YanyiteLike_R3` (`cac=0`) | `68.20 MiB` / `525.2 KB` | **`65.53 MiB`** / **`504.5 KB`** |

## 5. Verification Suites Passed

1. All 14 `origin/main` surface & task suites (`verification/test_surface_proximity_001.py`, `test_surface_proximity_pruning_001.py`, `test_surface_geometry.py`, `test_task_query.py`, `test_selected_task_query.py`, `test_surface_scan_host.py`, `test_surface_scope_regression.py`, `test_surface_tasks.py`, `test_surface_reference.py`, `test_surface_owned.py`, `test_surface_owned_task.py`, `test_nonplanar_local_surface.py`, `test_original_triangle_witness.py`, `test_source_origin_resolution.py`): **`243/243 OK`** (`skipped=3`).
2. [`test_kernel_050_p0_main_base.py`](file:///e:/bvh/benchmarks/test_kernel_050_p0_main_base.py) under `-O` (`4/4 OK`) and normal mode (`4/4 OK`).
3. [`run_kernel_050_p0_main_base.py`](file:///e:/bvh/benchmarks/run_kernel_050_p0_main_base.py) (`172/172` parity, 30-repeat paired benchmarks, 8 subprocess memory probes): **`P0_READY_FOR_MAIN_REVIEW`**.
