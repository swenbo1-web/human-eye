"""Audit added native traffic, local encode costs and protected-vertex/contact parity."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_originals import OUT, PREVIOUS, checked, instance, pin, read, select, write_new


def versions_and_contact(owner, case, truth, permitted):
    raw_input = checked(case["independently_reopened_initial_fixture"]["NATIVE.npz"])
    reference = case["independently_reopened_result"]
    delivery = read(owner / "DELIVERY.json")
    with np.load(raw_input, allow_pickle=False) as before, np.load(
            checked(delivery["readback"]["geometry"]), allow_pickle=False) as after:
        displaced = np.linalg.norm(after["world"]-before["world"], axis=1)
        changed = np.flatnonzero(np.any(before["local"] != after["local"], axis=1))
        assert displaced.max() <= truth["max_edit_m"] and np.all(permitted[changed])
        assert all(np.array_equal(before[key], after[key]) for key in ("triangles", "polygon_ids", "loops", "polys", "edges"))
    assert delivery["readback"]["exact_digest"] == reference["geometry_digest"]
    editing = case["stage"] == "post_apply_empty_query"
    assert bool(len(changed)) == editing
    contacts = []
    for path in owner.glob("business/*/contour/contact_full/STDOUT.json"):
        proof = read(path)
        assert proof["status"] == "pass" and proof["no_new_extra_pairs"] and proof["triangle_key_sets_match"]
        assert not proof["new_pairs"] and proof["before_triangle_keys_unique"] and proof["after_triangle_keys_unique"]
        assert proof["original_extra_pair_count"] == proof["after_extra_pair_count"] == 0
        contacts.append({"receipt": pin(path), "wall_s": proof["wall_s"], "cpu_s": proof["cpu_s"],
                         "before_pair_domain": proof["before"]["pair_domain"], "after_pair_domain": proof["after"]["pair_domain"],
                         "new_pairs": len(proof["new_pairs"]), "geometry_predicate": proof["source_geometric_predicate"]})
    assert len(contacts) == int(editing)
    return {"protected_vertex_rows": int(np.sum(~permitted)), "protected_moved_rows": 0, "changed_ids": changed.tolist(),
            "max_displacement_m": float(displaced.max()), "geometry_matches_historical_readback": True,
            "contact": contacts}


def usage(arm_receipt):
    record = read(checked(arm_receipt))
    owner = instance(checked(arm_receipt).parent / "server")
    calls = []
    for path in sorted(owner.glob("business/*/*/CLOCK.json")):
        clock = read(path)
        request, response = path.with_name("NATIVE_TX.bin"), path.with_name("NATIVE_RX.bin")
        assert request.stat().st_size == clock["tx_bytes"] and response.stat().st_size == clock["rx_bytes"]
        assert clock["received_status"] == "success" and clock["end_ns"] >= clock["start_ns"]
        native = read(path.with_name("BLENDER_RESULT.json"))
        assert native["owned_blender_pid"] == record["owned"]["actual"]["pid"]
        calls.append({"action": path.parent.name, "clock": pin(path), "native": pin(path.with_name("BLENDER_RESULT.json")),
                      "wall_ns": clock["end_ns"] - clock["start_ns"], "native_body_ns": native["native_command_ns"],
                      "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]})
    encodes = [{"work": pin(p), **read(p)} for p in sorted(owner.glob("business/*/CROP_WORK.json"))]
    decodes = [{"work": pin(p), **read(p)} for p in sorted(owner.glob("business/*/PIXEL_WORK.json"))]
    normal = [{"receipt": pin(p), **{k:v for k,v in read(p).items() if k != "sides"}}
              for p in sorted(owner.glob("business/*/contour/LOCAL_NORMAL.json"))]
    local = [{"work": pin(p), **{k: read(p)[k] for k in (
        "live_extra_source_expansions", "extra_render", "decoded_frames", "pixels_and_bindings_ns")}}
             for p in sorted(owner.glob("business/*/LOCAL_RECHECK.json"))]
    return owner, {"whole_gate_slot_ns": record["end_ns"] - record["began_ns"], "live_TCP_exchanges": len(calls), "calls": calls,
                   "live_TCP_tx_bytes": sum(c["tx_bytes"] for c in calls), "live_TCP_rx_bytes": sum(c["rx_bytes"] for c in calls),
                   "full_renders": sum(c["action"] in ("render", "local_render") for c in calls),
                   "fallback_render_wall_ns": sum(c["wall_ns"] for c in calls if c["action"] == "local_render"),
                   "candidate_live_recheck_source_expansions": sum(item["live_extra_source_expansions"] for item in local),
                   "normal_extra_source_expansions": sum(item["extra_source_expansions"] for item in normal),
                   "normal_extra_bvh_builds": sum(item["extra_witness_bvh_builds"] for item in normal),
                   "local_trace": normal, "local_compare": local, "pixel_decode": decodes, "crop_encode": encodes,
                   "cropped_images_encoded_including_controls": sum(item["count"] for item in encodes),
                   "crop_encode_and_source_check_ns": sum(item["encoding_and_original_identity_ns"] for item in encodes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, default=OUT)
    parser.add_argument("--gate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    start = perf_counter_ns()
    frozen = read(args.originals)
    gate = read(args.gate)
    assert gate["status"] == "pass" and gate["counts"]["passed"] == 4
    assert checked(gate["originals"]) == args.originals.resolve()
    fixed = PREVIOUS / "freeze/private/SCORING.json"
    truth_pin = read(fixed)["physical_truth"]["holdout"]
    truth = read(checked(truth_pin))
    with np.load(checked(truth["domain"]), allow_pickle=False) as data:
        permitted = data["permitted"]
    items = []
    for entry in gate["rows"]:
        case = select(frozen["cases"], lambda item: item["slot"] == entry["slot"])
        per_arm = {}
        for arm in "AB":
            owner, counters = usage(entry[arm])
            per_arm[arm] = {**counters, **versions_and_contact(owner, case, truth, permitted)}
        assert per_arm["A"]["changed_ids"] == per_arm["B"]["changed_ids"]
        items.append({"slot": entry["slot"], "per_arm": per_arm})
    write_new(args.output, {"status": "pass", "source": pin(__file__), "gate": pin(args.gate), "truth": truth_pin,
                           "domain": truth["domain"], "proof_scope": "engineering replay with extra reference and camera checks; not a model performance comparison",
                           "items": items, "wall_ns": perf_counter_ns()-start})
    print(pin(args.output))


if __name__ == "__main__":
    main()
