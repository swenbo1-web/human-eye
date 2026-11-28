# M6-PLUGIN-FIRST-ANSWER-001

[Result and original evidence](REPORT.md)

The benchmark compares two isolated tool catalogs on one installed release and one real Blender host per slot. The source reuses the accepted R2 app-server, read-only connector and owned Blender helpers. The recipes in `fixtures/`, `relay/` and `runtime/` explain their inputs and launch conditions. All model usage was inside the sealed run. The local run root, fixture hashes, permission checks, tool receipts and slot sequence are recorded in [EVIDENCE.json](EVIDENCE.json).

`reconstruct.py` pairs app-server receive offsets and monotonic timestamps with original relay requests, Blender identity and human-visible reply deltas. `analyze.py` first seals the arm-blind answer view and then uses the separately reviewed text and trace-linked evidence to calculate the four times, quality and the paired gates. `cost.py` accounts for actual posted requests, startup, exit and provider usage. `audit/recompute.py` derives a separate lifecycle and usage check from the original traffic. `seal.py` verifies the final index without running a model or opening Blender.

Local result builders use exclusive writes. Recomputing a result requires a new evidence output location to keep the original attempts. The checked-in files contain scripts, the report and local artifact hashes. The private scene, protocol logs and first-party account receipts live under the local run root.
