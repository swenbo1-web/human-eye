# Fixed independent-call Windows spawn preparation

One authorized A/S1/S2 offline G508 screen and one independent cancellation control passed under contract `0aba514da`. This is not a six-round ordinary-entry qualification or a production scheduler. Final raw index is `D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn/RESULTS.json`. The first static receipt is `spawn/preparation_001/STATIC_CHECKS.json`. Final preparation is `spawn/frozen_002/PREPARATION.json`; its `BUNDLE.json` pins the completed actual11-call G508 feed and the second static receipt. A pure monitoring toy first found an incorrect two-argument callback signature; the failure/source and unused first freeze remain under `preparation_failure_001` and `frozen_001`. The corrected three-argument PY_RETURN callback passed before any product kernel import or process start. The six frozen execution sources stayed unchanged through all actual runs.

## Actual single-screen result

| Arm | Inclusive outside call | Inner owned lifecycle | Job CPU | Simultaneous Job RSS peak |
| --- | ---: | ---: | ---: | ---: |
| A | 5098.4191 ms | 4984 ms | 4.84375 s | 77,783,040 B |
| S1 | 6130.1385 ms | 6016 ms | 5.796875 s | 128,315,392 B |
| S2 | 3480.7725 ms | 3359 ms | 5.671875 s | 189,194,240 B |

S2 reduced this single matched offline A window31.73%. All33 completed pair returns, Work, exact ranking/ties, native terminal pairs and exact integer returns matched the fixed originals. There were no reattempts or repeated successful scientific samples. Every owned Job was empty before handle close; all outside command processes then exited. `run_001/INDEX.json` and per-arm `SUPERVISOR.json`, `EVENTS.jsonl` and outer receipts preserve the whole first run.

The common startup from supervisor mark to parent ready was A578ms, S1735ms, S2516ms. From parent ready to first task it was A0ms at the clock's resolution, S1703ms, S2515ms. S2's two workers imported concurrently; both ready receipts arrived515ms after parent ready, followed by first dispatch. The observed515ms added critical segment already exceeds D48's109.063ms20% margin. D48 S2 therefore was not run. S2's measured task kernel span was2250ms, sum4234ms, maximum734ms. These nested spans are not added to the inclusive window.

Both S2 execution threads had verified masks1/4 on different frozen physical cores, nativePID25720/TID15284 and PID10884/TID6188. Raw QPC/counter capacity arithmetic gives1.9299118s overlap within task envelopes, which include operand assembly and terminal verification. CPU accrual is quantized: several measured task CPU deltas exceed their QPC wall duration. This is soft capacity evidence, not ETW switch-state observation or an exact pure-kernel interval proof. Root's independent31.25ms per task/core sensitivity retains approximately1.400s; retain that assumption and precision limit when citing it. The raw intervals and CPU values remain available for recomputation.

The shared Job RSS increment was111,411,200B. The outside supervisor is excluded from Job RSS. Job CPU is complete for owned descendants; outside-supervisor measured-window CPU is46.875/46.875/78.125ms. The original outer JSON field `outside_supervisor_OS_CPU_ns` actually measured the venv redirector handle, not the full real supervisor; the final index corrects that scope without altering the originals. Actual outside-supervisor import/startup CPU was not fully measured. Total request wall includes it. IPC sent376,480 bytes in both spawn arms; short IPC section clocks often read0 because `monotonic_ns` is coarse on this Python/Windows version. They are included in full wall and are not claimed free.

The separately authorized `cancel_001` wrote the existing signal after two dispatched, still-outstanding first tasks, zero accepted results and zero merge, with both actual worker PIDs confirmed alive. The outside controller received failure/cleanup26.5845ms after observation; the Job was empty and both PIDs were absent. There was no retry, publication capability, cache capability or completed result. The business supervisor's fail is the intended cancellation; the control result passes. Its quantized cleanup counter0 does not assert instantaneous teardown. `BEFORE_CANCEL.json`, signal, supervisor and `RESULT.json` are retained; `cancel_control.py` transcribes the executed driver and was not rerun.

No second independent heavy family, six-round qualification, ordinary dual-dispatch window or D48 dual sample was executed. All ownership was released and no executable source changed after freeze.

`owned_job.py` copies the original 039 `Job` body exactly. Its only edit is dropping unused imports from the original `common` import. The outer process creates an unnamed kill-on-close Job, creates the coordinator suspended without a visible window, assigns it before resume, and samples the simultaneous working-set sum and OS job CPU. Spawn children inherit Job ownership. On any failure or deadline the entire owned tree is terminated and verified empty; there is no persistent pool or retry.

## Legal data and source scope

The only product implementation is final049 F, source aggregate `7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c`, version `9.7.2+k049final`, 145 original files. PINS SHA is `d30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567`. Every coordinator and Worker verifies all original file hashes and its actual import origin before solving. No candidate source is edited or inserted.

Use the completed serial owner's `PAIR_BUNDLE.json`, not the old 049 aggregate CELL as a substitute for complete per-call returns. The expected export is:

```json
{
  "tasks": [{
    "task_id": "G508_0001", "ordinal": 1,
    "left": {"name": "Target", "object_id": "actual ID", "vertices": [], "faces": [], "vertices_dtype": "<f8", "faces_dtype": "<i4"},
    "right": {"name": "actual candidate", "object_id": "actual ID", "vertices": [], "faces": []},
    "options": {"retain_exact_rank": true},
    "expected_result": {"measurement_valid": true, "work": {"solver_path": "032"}},
    "original_options_descriptor": {
      "prepared_state_absent": true, "selected_solver_path": "032",
      "_mesh_cache": {"present": true, "ignored_by_selected_032": true}
    },
    "source_refs": {}
  }],
  "expected_rank": {}, "request": {}, "request_deadline_s": 30,
  "offline_independent_authorized": true
}
```

The example elides required actual arrays and result fields. `expected_result` must be the complete original F return including Work and `_exact_distance_sq`; a genuine successful original result is required. Original private option presence stays recorded rather than being replaced with invented nulls.

The first harness only admits the G508 residual subset with 2–11 known cold calls in original order and every face product strictly above16,384. This selects stock032 before preparation in final049. The actual outer query `_mesh_cache` is present, but final049's032 branch does not forward it. Nonempty prepared pair/tree/contact/holder dependencies are refused. This narrow proof does not license R3 small-pair caches, scan reorderings, LRU reuse, or common shared preparation. Vertices and native triangles are recreated as readonly binary64/int32 arrays without deduplication, reordering, transforms, changed face counts, or new solver flags.

## Freeze before dispatch

The separate sealed serial cost file is `{"task_kernel_ns":{"G508_0001":123}}` with every selected task exactly once. `prepare()` reads those costs, fixes LPT assignment by descending serial cost/original ordinal/ID, and restores original order within each lane. It imports no product code and solves nothing. It pins the completed export and all six executable harness files. No S2 cost can inform this mapping. `prepare_feed.py` performs the value-preserving adaptation from the original actual archive NPZ; its readonly int32 indices retain all original integer source rows from the standard int64 archive.

```powershell
D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe -E -s -B -X utf8 verification/m6_r3_pair_parallel_001/spawn/harness.py prepare --export PAIR_BUNDLE.json --costs COSTS.json --topology TOPOLOGY.json --out D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn/frozen_002
```

Root creates a plan and a distinct clearance only after serial and scientific gates. The plan shape is `{"request_id":"fixed unique invocation","bundle":FILE_PIN,"sources":SOURCE_PINS,"clearance":FILE_PIN}`. Clearance must have `status:"pass"`, `purpose:"offline_spawn"`, `allowed_arms:["A","S1","S2"]`, exact `bundle_sha256`, and the six exact `sources`. A file pin is `{path,bytes,sha256}`. Without it each real arm refuses before creating a Job.

```powershell
D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe -E -s -B -X utf8 verification/m6_r3_pair_parallel_001/spawn/run.py --plan PLAN.json --arm A --out D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn/run_001/A
```

Run S1 and S2 only when separately authorized. All output directories are exclusive-create. There is no automatic matrix, fallback execution, geometry regeneration, or reattempt.

## Meaning of evidence

All arms use the same stock surface function, exact original options, result verifier and stock `_rank_surface_results` reducer. Each result must match the entire frozen return encoding, including Work, binary64 values, exact rank, witness/direction statuses, and any originally present native provenance. A/S1/S2 all use the same original30-second absolute deadline starting before plan/source reads, launch/import and transfer. Workers receive only immutable numeric source rows, no Blender handles, production cache or publication capability. Parent accepts one in-flight task per lane and only matching request/source/task/deadline/input bindings. Ordered output and ties match the stock reducer; no row is accepted after the deadline. On cancel or failure all accepted partial facts are discarded, pending replies are drained or the Job is killed, with no late cache writes or public result.

`EVENTS.jsonl`, `BATCH_STATE.json`, `COORDINATOR.stdout/.stderr` and `SUPERVISOR.json` preserve first failures. Timings separate operand assembly, kernel work, JSON IPC, source validation, merge, ready/import window, and cleanup. Job CPU includes coordinator and child lifetimes. Working set is the observed simultaneous process sum sampled every10ms, not the sum of individual peaks; missing PID samples remain explicit. An outer full-request stopwatch must include the outside supervisor interpreter/startup and final receipt serialization, which its internal `full_lifecycle_ns` excludes. These offline costs are not the ordinary GUI acquisition or complete public request window.

Canonical native rows absent from the original business return are not invented or enabled as a new solver flag. On Python3.12 all three arms symmetrically use a per-code PY_RETURN event on the unchanged stock032 `_nearest_tree`; the callback reads actual terminal `best_pair` and exact integer return. Both must match the completed serial owner's separately pinned same-source diagnostic. No second solve, changed source, changed options or charged Work is introduced. The observed kernel wall includes this callback overhead. Full return equality plus native-terminal equality remains a parity test, not independent exhaustive geometric truth.

Native PID/TID, time-enclosing execution-thread CPU counters and QPC intervals are recorded. The native read-only relation0 topology is frozen before dispatch; it selects physical cores0/1, single logical processors0/2, masks1/4, QPC10MHz. A and S1 use lane0; S2 uses both. Workers set and read back both process and execution-thread affinity. No OS tracing is added. A conservative positive overlap lower bound subtracts all possible CPU outside each time intersection before subtracting intersection wall; only a positive remainder with verified different physical cores proves overlap. Zero means **unmeasured**, not disproof. Simultaneous processes or overlapping wall intervals alone do not establish it. Production ordinary order admission and cache commit/lifecycle integration require separate controls and are not claimed here. D48 is not a second independent family and its stateful R3 mesh cache is outside this first stock032-only proof. No selected alternative asset or synthetic heavy batch is introduced.
