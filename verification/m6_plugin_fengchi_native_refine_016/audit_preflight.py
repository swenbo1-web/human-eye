"""Verify the actual 016 engineering captures before any model turn."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit_capture import ROOT, pin, read, save
from audit_interaction import native_components, observer_components
from audit_versions import Snapshot, checked, compare_target, domain, equal


def same_snapshot(a, b):
    assert a.capable and b.capable and a.scene["pid"] == b.scene["pid"]
    assert a.scene["view"] == b.scene["view"] and a.scene["objects"] == b.scene["objects"]
    assert a.scene["filepath"] == b.scene["filepath"]
    assert a.data.keys() == b.data.keys() and all(equal(a.data[key], b.data[key]) for key in a.data)


def match_original(folder, action_pins):
    original, archived = native_components(folder)
    observer, recorded = observer_components(folder)
    raw = original + observer
    used = set()
    summary = []
    for action_pin in action_pins:
        app = read(checked(action_pin))
        matches = [row for row in raw if
                   (row["server"], row["rpc_id"]) not in used
                   and row["name"] == app["tool"] and row["server"] == app["server"]
                   and row["arguments"] == app["arguments"] and row["reply"].get("result") == app["reply"]]
        candidate, = matches
        used.add((candidate["server"], candidate["rpc_id"]))
        assert candidate["request_ns"] <= candidate["native_rx_ns"] <= candidate["forwarded_ns"] <= app["end_ns"]
        assert not candidate["reply"]["result"].get("isError")
        candidate["bound_actual_client_call"] = action_pin
        blocks = candidate["reply"]["result"]["content"]
        images = [b64decode(r["data"], validate=True) for r in blocks if r["type"] == "image"]
        summary.append({k: v for k, v in candidate.items() if k not in ("reply", "request")}
                       | {"images": [{"bytes": len(im), "sha256": sha256(im).hexdigest()} for im in images]})
    assert len(used) == len(raw)
    return original, observer, archived+recorded, summary


def evaluate(reference, pin_leaf):
    leaf_path = checked(pin_leaf)
    leaf = read(leaf_path)
    assert leaf["status"] == "pass" and leaf["model_submissions"] == 0
    assert leaf["app_close"]["exit_code"] == 0 and leaf["app_close"]["readers_joined"] and not leaf["app_close"]["pids"]
    terminal = leaf["gui_close"]
    assert terminal["process_reaped"] and terminal["source_unchanged"] and terminal["owned_copy_unchanged"]
    assert not terminal["released_port"]["any_listener"]
    assert leaf["connectors"] and all(item["owned_processes_reaped"] for item in leaf["connectors"])
    native_pid = leaf["owned_blender_pid"]
    outcome = leaf["status_gate"]
    assert outcome["initial_value"]["pid"] == native_pid
    natural = ("index", "loop", "has_custom_normals")
    assert all(outcome[k][field] == outcome["initial_value"][field]
               for k in ("edited_value", "restored_value") for field in natural)
    target = read(checked(reference["survey"]))["survey"]["object"]
    start = Snapshot(checked(leaf["initial_native"]))
    target_meta, mesh = start.mesh(target)
    assert start.scene["pid"] == native_pid and target_meta["mesh"]["has_custom_normals"]
    with np.load(checked(reference["native"]), allow_pickle=False) as fixture:
        assert np.array_equal(mesh["local"], fixture["vertices_local"])
        assert np.array_equal(mesh["corner_normal"], fixture["corner_normals"])
        assert np.array_equal(mesh["loop_vertex"], fixture["loop_vertex_indices"])
    masks = checked(reference["protected_domain"]["data"])
    permitted = domain(masks, "near_target_eye", len(mesh["local"]))
    original, observer, archives, raw = match_original(leaf_path.parent, leaf["calls"])
    ordinary = [row["name"] for row in original]
    assert len(ordinary) == 9 and ordinary.count("look") == 3 and ordinary.count("execute_blender_code") == 4
    states = []
    last = start
    for call in [row for row in original if row["name"] == "execute_blender_code"]:
        note = read(checked(call["audit"]))
        assert note["native_request_id"] == call["rpc_id"] and note["reply_sha256"] == call["reply_sha256"]
        assert note["native_rx_ns"] <= note["capture_started_ns"] <= note["capture_ended_ns"] <= call["forwarded_ns"]
        assert not note["possible_concurrent_native_execute"]
        snapshot = checked(call["audit"]).parent / "snapshot/RESULT.json"
        loaded = Snapshot(snapshot)
        assert loaded.capable and loaded.receipt == note["capture"] and loaded.scene["pid"] == native_pid
        states.append({"receipt": pin(snapshot), "binding": call["audit"],
                       "from_initial": compare_target(start, loaded, target, permitted),
                       "from_previous": compare_target(last, loaded, target, permitted),
                       "wall_ns": loaded.receipt["end_ns"] - loaded.receipt["began_ns"],
                       "native_cpu_ns": loaded.receipt["proof"]["native_cpu_ns"]})
        last = loaded
    setup, edit, persisted, restored = states
    assert setup["from_initial"]["status"] == "zero_source_mesh_change"
    assert edit["from_initial"]["coordinate_rows"] == [outcome["edited_value"]["index"]]
    assert edit["from_initial"]["changed_resolved_corner_rows"] > 0
    assert persisted["from_previous"]["status"] == "zero_source_mesh_change"
    assert not restored["from_initial"]["coordinate_rows"]
    assert restored["from_initial"]["changed_resolved_corner_rows"] > 0
    measured = [packet["images"][0]["sha256"] for packet in raw if packet["server"] == "blender_native" and packet["name"] == "look"]
    assert measured == [image["sha256"] for image in outcome["screenshots"]] and len(set(measured)) == 3
    saved = checked(outcome["saved"])
    assert saved.name == "result.blend"
    local = {}
    for observed in observer:
        job = observed["observer_native"]
        telemetry = read(checked(job))
        assert telemetry["pid"] == native_pid and telemetry["status"] == "observed"
        mode = telemetry["mode"]
        audit = outcome["observe"][("default" if mode == "material" else mode)]
        same_snapshot(Snapshot(checked(audit["before"])), Snapshot(checked(audit["after"])))
        local[mode] = {"image": audit["image"], "live_source": job, "clock": observed["observer_clock"],
                       "same_objects_native_geometry_and_view_state": True,
                       "version": telemetry["live_version_sha256"]}
    if local:
        assert local["material"]["version"] != local["compare_geometry"]["version"]
    return {"status": "observed", "receipt": pin_leaf, "live_pid": native_pid, "source": target_meta,
            "saved": outcome["saved"], "calls": raw, "archives": archives, "sidecar": states,
            "local_observer": local, "old_production_addon_report": outcome["native_status"],
            "ordinary_private_quit_cache": leaf["ordinary_private_quit_cache"],
            "temporary_cache_is_not_a_user_file": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    top = read(args.preflight)
    assert top["status"] == "pass" and top["native_catalogs_equal"] and top["model_submissions"] == 0
    baseline = ROOT / "fixtures/private/BASELINE.json"
    data = read(baseline)
    per_arm = {arm: evaluate(data, top["arms"][arm]) for arm in "AB"}
    assert not per_arm["A"]["local_observer"] and len(per_arm["B"]["local_observer"]) == 2
    assert [entry["from_initial"] for entry in per_arm["A"]["sidecar"]] == [
        entry["from_initial"] for entry in per_arm["B"]["sidecar"]]
    args.out.parent.mkdir(parents=True, exist_ok=False)
    save(args.out, {"status": "pass_live_interaction_evidence", "preflight": pin(args.preflight),
                    "baseline": pin(baseline), "audit_source": pin(__file__), "per_arm": per_arm,
                    "raw_rollback_note": "The witnessed coordinate and local probe restored; globally stored normals did not return to original bytes.",
                    "saved_file_independent_reopen": "Sealed separately by fixture lane."})
    print(pin(args.out))


if __name__ == "__main__":
    main()
