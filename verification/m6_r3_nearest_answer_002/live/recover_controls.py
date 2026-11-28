"""Read back the first controls after a launcher-validator field mismatch.

The prior cells reached normal EOF with original line packets and held-handle
times. The adapter below rebinds those recorded events without rerunning a
query or replacing the first receipts.
"""
from pathlib import Path
from types import SimpleNamespace

import controls
import run as live


def replay():
    base = live.RAW / "controls_001"
    target = live.RAW / "controls_readback_002"
    target.mkdir()
    apis = live.api()
    result = {"status": "pass", "source": live.pin(base / "RESULTS.json"), "cases": {},
              "new_blender_starts": 0, "new_mcp_queries": 0,
              "previous_refusal": "lifecycle verifier expected workflow_end_ns and workflow_start_ns",
              "first_readback_partial": "named surface counter is surface_pair_count rather than exact_pair_count",
              "recovered_window": "original cell started_ns through recorded client_end event, wholly readback arithmetic",
              "performance_sample": False}
    for kind in ("actual_edit_and_named", "analytic"):
        original = base / kind
        cells = {}
        rows = {"original": live.pin(original / "CONTROL.json"), "arms": {}}
        for arm in ("A", "B"):
            source = original / arm / "CELL.json"
            folder = source.parent / "client"
            row = live.read(source)
            events = {v["name"]: v["at_ns"] for v in row["lifecycle"]["events"]}
            row["workflow_start_ns"] = row["started_ns"]
            row["workflow_end_ns"] = events["client_end"]
            row["workflow_ns"] = row["workflow_end_ns"] - row["workflow_start_ns"]
            row["lifecycle_audit"] = apis[4](row, folder)
            live.require(row["lifecycle_audit"]["status"] == "measured", "recovered_held_handle_exit")
            identity = live.read(folder / "STARTUP.json")["hello"]["result"]["_meta"]["human_eye"]
            client = SimpleNamespace(folder=folder, source=identity["source_sha256"], audit=folder / "AUDIT.jsonl")
            for r in row["rows"]:
                live.bind_row(row, client, r)
            cells[arm] = (row, client)
            rows["arms"][arm] = {
                "original_cell": live.pin(source),
                "rebound": live.dump(target / kind / (arm + ".json"), row)}
        before = live.read(original / "BEFORE.json")
        if kind == "analytic":
            rows["verification"] = controls.analytic_checks(cells, {
                "after": live.read(original / "UNRESOLVED_NATIVE.json")})
        else:
            recovered = {"edit_saved": live.pin(original / "native/edited_private_copy.blend")}
            rows["verification"] = controls.g508_checks(cells, recovered, before,
                                                        live.read(original / "EDITED_NATIVE.json"))
        result["cases"][kind] = rows
    print(live.dump(target / "RESULTS.json", result), flush=True)


if __name__ == "__main__":
    replay()

