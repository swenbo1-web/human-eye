# Independent local recomputation

Run the audit after the driver seals a stage. The script uses the standard library, reads the original 002 artifacts and current R1 artifacts, and writes one new JSON receipt inside the private R1 raw directory.

```powershell
python -I -B -X utf8 verification/m6_r3_nearest_answer_002_r1/audit/recompute.py D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/audit/FINAL_RECOMPUTE.json
```

Use `--baseline-only` for an original 002 recheck. Use `--preflight-only` if formal R1 slots are still pending. Unstarted slots keep their frozen positions. A stage directory with no terminal seal cannot qualify as a result.

The independent checks reconcile the sealed prefix, exact prompt bytes in the app-server request, thread and turn identifiers, final reply bytes, cumulative provider token notifications, and the effective isolation policy read back from the actual process. The ordinary tool proof binds relay TX/RX to the original service request ID, trace ID, actual installed source, live source fingerprint, and the model turn's clock.

The preflight geometry check uses the isolated copy's file SHA, current Blender snapshot, and the prior independent read-back of the saved source. All objects have identical triangles projected to the same plane axes, with each triangle in a distinct parallel plane. The code computes distances independently as exact rational plane gaps. The final answer's name and distance lexical checks supplement the report's answer judgment.

Reply wait covers prompt delivery through final text. Both the two-turn driver gap and whole-window time remain observable. Relay intervals use a wall union so overlaps do not inflate wait. The original service's capture and solver-wrapper spans are separate measurements. Thread token totals are cumulative and are taken once per slot. Amounts billed stay unknown when the provider supplies no price receipt. The original scoring data is never opened by this audit.

For a two-turn slot, a retained service lifetime has its own receipt. The original-service trace process IDs are also shown per turn. Cache claims require the actual current observation's Work fields. Files in a slot being present, sharing an app thread, or listing MCP tools do not establish a successful geometry call.

