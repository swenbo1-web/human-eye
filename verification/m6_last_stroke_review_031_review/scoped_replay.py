"""Local retrospective for the 031 strokes. Only report signed errors for confirmed native edit IDs."""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify import PREV, ROOT, checked, hash_file, native_state, production, read


def replay(case):
    slot = ROOT / "runtime/formal_001" / case
    rows, _, _ = production(slot)
    trial, = [r["body"] for r in rows if r["body"].get("status") == "previewed"]
    revert, = [r for r in rows if r["body"].get("status") == "reverted"]
    assert revert["args"]["preview_ref"] == trial["preview_ref"]
    evidence = trial["periphery"]
    assert evidence["visibility_authorization"] == "native_outward_view_witness_required"
    intake = read(PREV / "intake" / (case + ".json"))
    reg = read(checked(intake["registration"]))
    reference = read(checked(intake["measurement"]))["reference"]
    ref_file = Path(reference["path"])
    assert hash_file(ref_file) == reference["sha256"]
    ref = np.asarray(read(ref_file)["positions_world"])
    accepted = read(PREV / "intake/ACCEPTED_BASELINES.json")[case]["native"]
    stroke = read(PREV / "scoring/model_selected_001/READBACK.json")["per_case"][case]["new_native"]
    with np.load(checked(accepted["arrays"]), allow_pickle=False) as a, np.load(checked(stroke["arrays"]), allow_pickle=False) as b:
        before, after, tris = a["world"], b["world"], a["triangles"]
        assert np.array_equal(tris, b["triangles"])
        changed = np.flatnonzero((a["local"] != b["local"]).any(axis=1))
    assert native_state(slot, "AFTER") == native_state(slot, "SELECTED")
    medium_hash = native_state(slot, "AFTER")["evaluated"]
    assert np.array_equal(changed, sorted(evidence["changed_vertices"]))
    ids = np.asarray(sorted(evidence["writable_vertices"]), dtype=np.int64)
    assert set(ids) <= set(intake["authorized_transition_native_vertices"]) & set(reg["transition_vertices"])
    protected = set(evidence["locked_vertices"]).union(*(set(v) for v in reg["hard_regions"].values()))
    assert not protected.intersection(ids) and not set(changed).difference(ids)
    scale = 1000 * reg["units_m"]
    direction = np.asarray(reg["view_direction_outward"], float)
    direction /= np.linalg.norm(direction)
    limit = evidence["measurement"]["classification_threshold_mm"]
    points = []
    for vertex in ids:
        orig, viewed = (float((ref[vertex] - coords[vertex]) @ direction * scale) for coords in (before, after))
        face = int(np.flatnonzero((tris == vertex).any(axis=1))[0])
        points.append(dict(vertex=int(vertex), incident_triangle=face, triangle_vertices=tris[face].tolist(),
                           changed_mm=float(np.linalg.norm(after[vertex] - before[vertex]) * scale),
                           medium_gap_mm=orig, viewed_gap_mm=viewed))
    assert all(p["medium_gap_mm"] > limit + .003 and abs(p["viewed_gap_mm"]) <= limit - .003 for p in points)
    return dict(basis="030 same-geometry cold arrays; 031 raw real preview and revert. IDs qualified by 031 before writing. "
                      "Triangle listed for membership. This retrospective does not claim after-pose visibility for every incident face.",
                pose=reg["frame"], scope=trial["scope_ref"], previous=trial["selected_preview_ref"], viewed=trial["preview_ref"],
                previous_geometry=trial["selected_geometry_sha256"], viewed_geometry=trial["evaluated_geometry_sha256"],
                approved_ref=reference["sha256"], verified_threshold_mm=limit,
                historically_confirmed_subset=len(points), before_above=len(points), viewed_above=0, after_revert_above=len(points),
                protected_changed=0, changed_outside_reported_ids=0, after_revert_state="confirmed_selected_medium",
                current_f32_sha256=medium_hash, historical_view_is_current=False, local_points=points)


if __name__ == "__main__":
    result = {"kind": "independent_read_only_historical_replay", "writes": 0,
              "asset_results": {case: replay(case) for case in ("face", "richie")}}
    (HERE / "SCOPED_REPLAY.json").write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf8"))
