# M3 BVH 060-P1 Handoff (`codex/m3-bvh-p1-main-060`)

- **Branch**: `codex/m3-bvh-p1-main-060`
- **Freeze Tag**: `freeze/m3-bvh-060-p1-main-base`
- **Base Commit (`origin/main`)**: `e0597ddaadc9dcc24946e5fbde17ade392bf91d3` (`9.7.2+k049final` + M4 PR #2)
- **P0 Freeze Baseline**: `freeze/m3-bvh-050-p0-main-base` (`25fc6326658c17f3e52f842be5c5fb26d9546e58`)
- **Upstream Research Source**: `origin/codex/m3-bvh-scan-060` (`88d6db24c`, integrating the full verified pure-Python chain `050-P0 -> 051 -> 052 -> 054 -> 055 -> 056 -> 060`)
- **Runtime Identity (`runtime_source_sha256`)**: `8a62d6f867bc5608644eaaa25fbdab767b49ef92d5fc8c8cd4218a9110125ed6` (`150` runtime files — unchanged vs `origin/main`)
- **Verdict**: `P1_READY_FOR_MAIN_REVIEW`

## Changed Runtime Files (`8` files vs `origin/main`)

1. [`human_eye_plugin/surface_geometry.py`](file:///e:/bvh/human_eye_plugin/surface_geometry.py) (`050-P0` flat SAH BVH build)
2. [`human_eye_plugin/surface_proximity.py`](file:///e:/bvh/human_eye_plugin/surface_proximity.py) (`050-P0` dyadic frame/inlines/checkpoints/observer + `051` 032 bounded features + `056` `_ScanTreeCache` + `060` `_first_bounded_contact`)
3. [`human_eye_plugin/_surface_proximity_032.py`](file:///e:/bvh/human_eye_plugin/_surface_proximity_032.py) (`051` bounded features + `052` root-bounded exact plane/AABB predicates + `054` exact 1D crossing-axis slices)
4. [`human_eye_plugin/task_query.py`](file:///e:/bvh/human_eye_plugin/task_query.py) (`051` `surface_nearest_result` pre-tree `_NearestSeparation`)
5. [`human_eye_plugin/surface_scan.py`](file:///e:/bvh/human_eye_plugin/surface_scan.py) (`056` `_ScanTreeCache` session binding)
6. [`human_eye_plugin/scene_residency.py`](file:///e:/bvh/human_eye_plugin/scene_residency.py) (`055` `_encode_capture` copy hook & `SceneDeltaDecoder._decode(..., owned_payload=True)`)
7. [`human_eye_plugin/blender_host.py`](file:///e:/bvh/human_eye_plugin/blender_host.py) (clean 3-way merge preserving M4 PR #2 + `052` `marshal` resident snapshot + `055` `_nearest_delta_json`)
8. [`human_eye_plugin/blender_mcp_host.py`](file:///e:/bvh/human_eye_plugin/blender_mcp_host.py) (clean 3-way merge preserving M4 PR #2 + `055` synchronous nearest wire path)

Plus [`.gitignore`](file:///e:/bvh/.gitignore) and 5 self-contained P1 qualification files (`test_kernel_060_p1_main_base.py`, `run_kernel_060_p1_main_base.py`, `KERNEL_060_P1_RESULTS.json`, `KERNEL_060_P1_REVIEW.md`, `KERNEL_060_P1_HANDOFF.md`).

## Next Optional Steps After Reviewing / Integrating P1
- **C++ Hotpaths (`062` / future `063`)**: Pure-Python `060` is now cleanly staged and frozen on `codex/m3-bvh-p1-main-060`. Any C++ native extension (`062` `native/exact_features.cpp` + `attention_pixels.cpp` or future full `063` C++ traversal) requires updating `pyproject.toml` / packaging compatibility tags (`win_amd64` instead of `py3-none-any`) and should branch atop this frozen `P1` baseline.
- **032 Pre-Tree Cross-Pair Exclusion (`053` finding)**: Still yields ~83% extra savings on heavy G508-like scenes by skipping `9/11` `032` builds, but requires explicit opt-in query semantics for exhausted-budget cases (`pair129` `partial` -> `complete`).
