# M3 BVH 060-P1 Review (`050 -> 060` Pure-Python Chain atop `origin/main`)

- **Branch**: `codex/m3-bvh-p1-main-060`
- **Base Commit (`origin/main`)**: `e0597ddaadc9dcc24946e5fbde17ade392bf91d3` (`9.7.2+k049final` + M4 PR #2)
- **P0 Freeze Baseline (`freeze/m3-bvh-050-p0-main-base`)**: `25fc6326658c17f3e52f842be5c5fb26d9546e58` (`e0fe57b42cddb88dc7db589e43a79dcc6f8a43af`)
- **Runtime Identity (`runtime_source_sha256`)**: `8a62d6f867bc5608644eaaa25fbdab767b49ef92d5fc8c8cd4218a9110125ed6` (`150` files — unchanged file count vs `origin/main` `36d5d99097a73ca8b888e9e299a8ff143c234adbc70f33d346f176d4212afae1`)
- **Modified Runtime Files (`8` files, 0 added runtime files, 0 C++/binary extensions)**:
  - [`human_eye_plugin/surface_geometry.py`](file:///e:/bvh/human_eye_plugin/surface_geometry.py) (`192a52d04a38c427552d18ac6394db695b82474e8e68108baad0503ce274849b`)
  - [`human_eye_plugin/surface_proximity.py`](file:///e:/bvh/human_eye_plugin/surface_proximity.py) (`21da5792126dd1d0c99b1b4578919b69af28b3d88c74d5d698b501470f9c2328`)
  - [`human_eye_plugin/_surface_proximity_032.py`](file:///e:/bvh/human_eye_plugin/_surface_proximity_032.py)
  - [`human_eye_plugin/task_query.py`](file:///e:/bvh/human_eye_plugin/task_query.py) (`314e1f9148f01b56d84538e8683b4d9e1fe155fb5532775ec113c4ccc1527476`)
  - [`human_eye_plugin/surface_scan.py`](file:///e:/bvh/human_eye_plugin/surface_scan.py)
  - [`human_eye_plugin/scene_residency.py`](file:///e:/bvh/human_eye_plugin/scene_residency.py)
  - [`human_eye_plugin/blender_host.py`](file:///e:/bvh/human_eye_plugin/blender_host.py) (`7fa54d4dd77eee2d4a88121842699b9a2487efe967e62e232bf2b9d43956262c`)
  - [`human_eye_plugin/blender_mcp_host.py`](file:///e:/bvh/human_eye_plugin/blender_mcp_host.py)
- **Full Results JSON**: [KERNEL_060_P1_RESULTS.json](file:///e:/bvh/benchmarks/KERNEL_060_P1_RESULTS.json)

## 1. Verdict & Exact Parity Gate

- **Verdict**: **`P1_READY_FOR_MAIN_REVIEW`**
- **`guard_regressions`**: `[]`
- **Exact Parity Checks Passed**: **`30/30`** (`surface_sig` & full `work` dicts across all single R3/032 pairs, `surface_nearest_result` public fields & denominator invariants + independent `Fraction` re-verification of all `77` `pretree_exclusions` across D48-like / G60-like / Assembly24-like captures, `surface_scan_result` matches/coverage/unresolved parity, and `BlenderSceneHost` `marshal` / `_nearest_delta_json` / `SceneDeltaDecoder` round-trip parity).

## 2. Integrated Optimizations (`050-P0 -> 060`)

| Stage | Component | Preserved `origin/main` Contracts |
| :--- | :--- | :--- |
| **`050-P0`** | Contiguous flat SAH BVH build (`surface_geometry.py`), common-exponent dyadic `_integer_frame`, closure-free `_FastWitnessProjection`, `fast_ints`, `R1-05` `_CacheBuildBudget.checkpoint` & `R1-06` observer | Identical `work` ledger, `contained_zero_fifo`, `_use_032_surface` routing (`032`/`r3`) |
| **`051`** | `task_query.py::surface_nearest_result` pre-tree `_NearestSeparation` (referenced-vertex dyadic AABB + focal-memoized `witness_axis`), plus `_surface_proximity_032.py` bounded integer leaf features (`_bounded_032_features`) | Preserves ties (`==` never pruned), unresolved peers, cancellation checkpoints, exact `032` feature budget order |
| **`052`** | `_surface_proximity_032.py` root-bounded exact integer plane & AABB predicates (`fast_ints=True`), `BlenderSceneHost` `marshal` snapshot detachment for resident nearest captures | Preserves wide-coordinate fallback and document byte-budget refusal before/after display refresh |
| **`054`** | `_surface_proximity_032.py` exact 1D crossing-axis interval separation (`_crossing_axis_interval`) for strict bounded non-parallel triangles | Preserves touching, coplanar, overlapping witness points and work charges |
| **`055`** | Synchronous resident delta wire emission (`_nearest_delta_json`) & owned payload decode (`SceneDeltaDecoder._decode(owned_payload=True)`) | Public `capture_delta`/`apply` remain deeply detached; failed decodes leave prior baseline intact |
| **`056`** | Query-local translation-equivalent SAH BVH reuse (`_ScanTreeCache`) in `surface_scan.py` & `surface_proximity.py` | Identical tree structure, build work ledger (`consume`), and early-exit cancellation prefixes |
| **`060`** | R3 bounded first-contact slice short-circuit (`_first_bounded_contact` / `_intersection_with_planes(..., fast_ints=True, first_only=True)`) | Identical first contact, plane distances, and `work` tick sequence |

## 3. 3-Arm Paired Benchmarks (`MAIN_049` vs `P0_050` vs `P1_060`)

### A. End-to-End `task_query.surface_nearest_result` (NumPy validated captures)

| Workload | Cache | `MAIN_049` (ms) | `P0_050` (ms) | `P1_060` (ms) | Cumulative (`P1 vs MAIN`) | Incremental (`P1 vs P0`) | Pre-Tree Excluded / Kernel Calls |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Nearest_D48Like_47pairs` (`30x`) | uncached | `422.91` | `388.42` | **`64.23`** | **`+84.90%`** (`30/30`) | **`+83.59%`** (`30/30`) | `46 / 47` (`1` kernel call) |
| `Nearest_D48Like_47pairs` (`30x`) | cached_repeat | `136.90` | `137.45` | **`60.15`** | **`+56.07%`** (`30/30`) | **`+56.15%`** (`30/30`) | `46 / 47` (`1` kernel call) |
| `Nearest_G60Like_11pairs` (`30x`) | uncached | `153.05` | `145.02` | **`26.22`** | **`+82.86%`** (`30/30`) | **`+82.00%`** (`30/30`) | `10 / 11` (`1` kernel call) |
| `Nearest_G60Like_11pairs` (`30x`) | cached_repeat | `89.69` | `89.61` | **`21.56`** | **`+75.81%`** (`30/30`) | **`+75.75%`** (`30/30`) | `10 / 11` (`1` kernel call) |
| `Nearest_Assembly24Like_23pairs` (`30x`) | uncached | `207.35` | `194.85` | **`41.80`** | **`+79.85%`** (`30/30`) | **`+78.53%`** (`30/30`) | `21 / 23` (`2` kernel calls) |
| `Nearest_Assembly24Like_23pairs` (`30x`) | cached_repeat | `105.43` | `105.30` | **`34.51`** | **`+67.28%`** (`30/30`) | **`+67.09%`** (`30/30`) | `21 / 23` (`2` kernel calls) |
| `Nearest_032Heavy_5pairs` (`15x`) | uncached | `789.39` | `773.50` | **`411.92`** | **`+47.95%`** (`15/15`) | **`+46.79%`** (`15/15`) | `0 / 5` (`5` `032` calls: `051+052+054`) |
| `Nearest_032Heavy_5pairs` (`15x`) | cached_repeat | `87.52` | `87.93` | **`21.11`** | **`+75.74%`** (`15/15`) | **`+75.89%`** (`15/15`) | `0 / 5` (warm validation + cache lookup) |
| `Nearest_TiedOverlapping_12pairs_Guard` (`30x`) | uncached | `146.24` | `140.90` | **`72.49`** | **`+50.26%`** (`30/30`) | **`+48.37%`** (`30/30`) | `0 / 12` (zero exclusion guard) |
| `Nearest_TiedOverlapping_12pairs_Guard` (`30x`) | cached_repeat | `90.73` | `91.21` | **`26.08`** | **`+71.15%`** (`30/30`) | **`+71.31%`** (`30/30`) | `0 / 12` (warm lookup) |

### B. End-to-End `surface_scan`, Direct Kernel Pairs & Capture Delta Round-Trip

| Category & Workload | `MAIN_049` (ms) | `P0_050` (ms) | `P1_060` (ms) | Cumulative (`P1 vs MAIN`) | Incremental (`P1 vs P0`) | Faster Slots |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Scan_G60Like_12Obj_66pairs__uncached` (`30x`) | `441.12` | `404.38` | **`283.83`** | **`+35.75%`** | **`+29.83%`** | `30/30` / `30/30` |
| `Scan_TranslatedIdentical_12Obj_66pairs__uncached` (`30x`) | `258.56` | `235.26` | **`146.77`** | **`+43.20%`** | **`+37.48%`** | `30/30` / `30/30` |
| `Tilted_162x162_032_Heavy` (`032`, `25x`) | `144.60` | `145.51` | **`93.01`** | **`+35.82%`** | **`+36.01%`** | `25/25` / `25/25` |
| `HighRes_512F_032_Heavy` (`032`, `8x`) | `923.27` | `926.91` | **`296.29`** | **`+67.85%`** | **`+67.96%`** | `8/8` / `8/8` |
| `Contact_Intersecting_72F_R3` (`r3`, `30x`) | `10.76` | `9.94` | **`9.26`** | **`+13.90%`** | **`+6.69%`** | `29/30` / `28/30` |
| `Tilted_90x90_R3_Guard` (`r3`, `30x`) | `34.92` | `29.30` | **`29.29`** | **`+16.00%`** | `-0.19%` (`+0.05ms`) | `28/30` / `13/30` |
| `Asymmetric_520x10_R3_Guard` (`r3`, `30x`) | `46.07` | `39.05` | **`38.98`** | **`+15.30%`** | `+0.24%` | `29/30` / `18/30` |
| `Contained_192x12_YanyiteLike_R3_Guard` (`r3`, `30x`) | `8.03` | `7.08` | **`7.06`** | **`+11.72%`** | `+0.01%` | `29/30` / `15/30` |
| `Capture_ResidentNearest_MarshalAndDelta_30x` | `1.441` | `1.438` | **`0.867`** | **`+40.06%`** | **`+39.95%`** | `30/30` / `30/30` |

## 4. Independent Subprocess OS Memory Probes

| Workload | `MAIN_049` Peak WS / `tracemalloc` | `P0_050` Peak WS / `tracemalloc` | `P1_060` Peak WS / `tracemalloc` |
| :--- | :--- | :--- | :--- |
| `Nearest_D48Like_47pairs` | `73.03 MiB` / `2078.0 KB` | `73.10 MiB` / `2079.1 KB` | `73.77 MiB` / **`1581.3 KB`** (`-23.9%` TM) |
| `Nearest_032Heavy_5pairs` | `73.37 MiB` / `1352.0 KB` | `72.79 MiB` / `1351.5 KB` | `74.03 MiB` / `1355.0 KB` |
| `Scan_G60Like_12Obj_66pairs` | `73.00 MiB` / `1117.6 KB` | `72.77 MiB` / `1118.2 KB` | `73.51 MiB` / `2541.5 KB` (`_ScanTreeCache` bounds residency) |

## 5. Verification Summary

1. **21 `origin/main` verification suites** (all 14 surface/geometry/task suites + `test_blender_host_contracts`, `test_blender_mcp_host`, `test_blender_process_residency`, `test_live_spatial_mcp`, `test_m4_capture_001`, `test_active_observation_host`, `test_source_region_display_host`): **`331/331 OK`** (`skipped=3`).
2. [`test_kernel_060_p1_main_base.py`](file:///e:/bvh/benchmarks/test_kernel_060_p1_main_base.py): **`10/10 OK`** under both normal Python and `python -O`.
3. [`run_kernel_060_p1_main_base.py`](file:///e:/bvh/benchmarks/run_kernel_060_p1_main_base.py): **`30/30`** parity checks, 3-arm paired benchmarks, and 9 subprocess OS memory probes -> **`P1_READY_FOR_MAIN_REVIEW`**.
