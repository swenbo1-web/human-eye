# App-server and Pro runner

The runner opens the same isolated Codex app-server and Pro model used for 002. Each cell receives only its frozen question. The model is shown all six production tools, with supported approval for the four read-only tools and no approval for the two write-capable entries. Native read tools are absent in this isolated configuration.

From the implementation worktree, use the existing private Python installation:

```powershell
$python = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
& $python -B verification/m6_plugin_nearest_guidance_003/runtime/run.py qualify --qualification-dir qualification_002
```

Qualification opens real app-server clients and production stdio children on an inert private loopback. It does not call a scene tool or submit a model turn. Duplicate directory names are rejected. The original qualification retained a missing relay self-receipt during normal app shutdown. The second retrieves actual termination status from owned process handles and verifies the app job is empty.

Formal execution depends on `FORMAL_RUN_GATE.json` with pinned trial, actual catalog qualification and independent live wire qualification. Open this phase once, on the approved machine only.

```powershell
& $python -B verification/m6_plugin_nearest_guidance_003/runtime/run.py formal --qualification-dir qualification_002
```

Raw files are below `D:/HumanEye/runs/M6-PLUGIN-NEAREST-GUIDANCE-003/runtime`. The fixed result contains ten independent slots and one terminal seal. A slot writes a submission boundary before launching its only possible model turn. Both app-server and relay packets retain monotonic receive offsets. The model turn guard interrupts at the deadline or after a tool attempt exceeds the observed budget. The relay forwards tool traffic directly to the production dispatcher. Its clocks and actual app events are separate evidence for operational replies and client-side rejections. Winner correctness and the first readable grounded answer are checked independently after sealing.

