"""Verify actual 057 paired point refusal behind the same registered foreground."""
from __future__ import annotations
from pathlib import Path
from unittest.mock import patch

import candidate058 as bench
import run058 as run

ROOT, app, scene = run.ROOT, run.app, run.scene
need, pin, read, put = run.need, run.pin, run.read, run.put


def probe(leaf, client, opened, info, result, label, ref, selected, baseline):
    args = {"op": "review", "profile_detail": "opposite_eye_change",
            "measurement_detail": "points", "preview_ref": "current", "session_id": run.SESSION,
            "reference_ref": ref}
    reply, body, receipt = run.earlier.run_wire(leaf, client, opened, result, args)
    appearance = leaf / "ACTUAL_FOREGROUND.json"
    need(reply["isError"] and body == {
        "status": "unknown", "preview_ref": None, "read_only": True, "writes": 0,
        "bilateral_change": {"status": "unknown", "reason": "historical_live_reopen_does_not_match_pinned_draft", "writes": 0}
    } and read(appearance)["status"] == "pass", "Actual pre-existing paired points failed closed wrongly")
    return {**receipt, "native_foreground": pin(appearance), "returned_no_point_values": True}


def main():
    run.prepare()
    stock = read(ROOT / "candidate_B/PRODUCT.json")
    path = (ROOT / "candidate_B/src").resolve(strict=True)
    record = {"path": str(path), "product": scene.select(path, stock["commit"])}
    need(record["product"] == stock["product"] and stock["commit"] == "a3e5d32f8a7038c196ceac1831bf3fa0ae393049", "Wrong frozen output")
    folder = ROOT / "preflight/paired_foreground_001"
    folder.mkdir(parents=True, exist_ok=False)
    with (patch.object(app, "CONTROLS", {"foreground": ("light", "base", True, ("paired_unknown",))}),
          patch.object(scene, "owned", bench.mounted(scene.owned)),
          patch.object(app, "capture_call", probe), patch.object(app, "direct_wire", run.earlier.exact_direct)):
        actual = app.case(folder / "foreground", "B", record, "foreground")
    passed = (run.previous.safe(actual) and actual.get("direct_wire") and actual["status"] == "preflight_transport_read"
              and actual["observed_turn_submissions"] == 0)
    put(folder/"RESULT.json", {"status": "pass" if passed else "failed", "models": 0,
                               "actual": pin(folder/"foreground/RESULT.json"), "product": record})
    return passed


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

