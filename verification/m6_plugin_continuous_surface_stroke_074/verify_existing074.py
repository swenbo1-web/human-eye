"""Cold-reopen the original 074 saved files by their existing operation IDs."""
from pathlib import Path
import json
import sys
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run074 import ROOT, old


def matches(result, first, cached, unknown, before, after):
    evidence = first["value"].get("verification", {})
    mesh = evidence.get("readback", {})
    return bool(before == after and not first["is_error"] and first["value"].get("verified")
                and mesh.get("evaluated_geometry_sha256") == result["preview"]["evaluated_geometry_sha256"]
                and mesh.get("base_geometry_sha256_from_zero_weight") == result["preview"]["base_geometry_sha256"]
                and evidence["process"]["pid"] == mesh["pid"] != result["save"]["saved_host_pid"]
                and evidence["process"]["process_reaped"] and all(mesh["checks"].values())
                and not cached["is_error"] and cached["value"].get("verification_cache_hit")
                and cached["value"]["verification"]["process"]["pid"] == mesh["pid"]
                and not cached["value"]["save_reapplied"] and unknown["is_error"]
                and unknown["value"].get("status") == "unknown" and not unknown["value"]["saved"])


def verify(method, product):
    start = perf_counter_ns()
    original = ROOT / "ordinary_geometry" / "live_004" / "smile" / method
    output = ROOT / "ordinary_geometry" / "reopen_original_001" / method
    output.mkdir(parents=True, exist_ok=False)
    result = old.read(original / "RESULT.json")
    path = Path(result["delivery"]["path"])
    receipt = path.with_suffix(".json")
    before = old.pin(path), old.pin(receipt)
    old.need(before[0] == result["delivery"], "Originally saved bytes changed")
    config = old.read(original / "ARMED.json")
    source, runtime = Path(product["path"]), product["product"]["identity"]
    old.inherited.ROOT = ROOT
    old.inherited.SESSION = old.SESSION
    old.inherited.set_source(source)
    old.need(old.inherited.older.verify_product(product["product"]["commit"]) == product["product"],
             "Exact reopen source identity differs")
    config.update(project_root=str(source), expected_identity={"source_sha256": runtime["source_sha256"]},
                  state_file=str(output / "STATE.json"), audit_file=str(output / "AUDIT.jsonl"))
    config = old.put(output / "ARMED.json", config)
    with old.inherited.r1.client(output / "stdio", Path(config["path"]), runtime) as rpc:
        slot = old.inherited.Slot(output, rpc)
        saved = result["save"]
        slot.ask("ORIGINAL_OPERATION_COLD_REOPEN", "verify_delivery", operation_id=saved["operation_id"])
        slot.ask("ORIGINAL_OPERATION_CACHED", "verify_delivery", operation_id=saved["operation_id"])
        slot.ask("WRONG_OPERATION", "verify_delivery", operation_id="absent-074-control")
    return audit(method, started=start, pinned=before)


def audit(method, *, started=None, pinned=None):
    original = ROOT / "ordinary_geometry" / "live_004" / "smile" / method
    output = ROOT / "ordinary_geometry" / "reopen_original_001" / method
    result = old.read(original / "RESULT.json")
    path = Path(result["delivery"]["path"])
    after = (old.pin(path), old.pin(path.with_suffix(".json")))
    evidence_paths = [output / f"{name}.json" for name in
                      ("ORIGINAL_OPERATION_COLD_REOPEN", "ORIGINAL_OPERATION_CACHED", "WRONG_OPERATION")]
    evidence = [old.read(path) for path in evidence_paths]
    if started is None:
        # The first scorer incorrectly expected a missing operation not to be
        # an MCP error. Replay those exact receipts without another reopen.
        historic = old.read(output / "RESULT.json")
        old.need(historic["file_and_save_receipt_identical"] and result["delivery"] == after[0],
                 "Original saved-file identity is unavailable")
        wall = historic["wall_ns"]
        name = "AUDIT_EXISTING.json"
    else:
        old.need(after == pinned, "The verification modified its saved file or receipt")
        wall = perf_counter_ns() - started
        name = "RESULT.json"
    return old.put(output / name, {"passed": matches(result, *evidence, after, after),
        "receipts": [old.pin(path) for path in evidence_paths], "file_and_receipt": list(after), "wall_ns": wall,
        "same_receipts_without_reopen": started is None})


if __name__ == "__main__":
    for selected in ("continuous_total", "continuous_peak"):
        outcome = audit(selected) if sys.argv[1] == "--audit" else verify(selected, old.read(Path(sys.argv[1])))
        print(json.dumps(outcome, ensure_ascii=False), flush=True)
