"""Retrospective audit of registered eye measurements, packet size and vertex coverage.

Predictions use the public reply or its visible source rows. Private case labels
and the two complete meshes enter only the independent scoring step.
"""

import argparse
import hashlib
import io
import json
import math
from collections import Counter
from pathlib import Path, PureWindowsPath
from statistics import median

import numpy as np


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
BATCHES = {
    "016": ("M6-PLUGIN-FENGCHI-NATIVE-REFINE-016", "103aae6478a89b88db31d9756c898292c4dcb258169fc7e03c1130b8d7ac90d2"),
    "016R1": ("M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1", "a1fc9adcb917277ee63c9c9a59e222796868d1189059c010b070fbaf2fddd74f"),
    "018": ("M6-PLUGIN-EYE-CAUSE-018", "7beedf2ab860df00657db7b9ddcbe042472d5f0ee03eab57945bd79f90838e48"),
    "019": ("M6-PLUGIN-EYE-FIRST-REPLY-019", "ce5b16352e662f4f47f6d7bcbbe9e3fe0ab5c0240f949f82bcedcebbf500b399"),
    "020": ("M6-PLUGIN-EYE-SUMMARY-ORDER-020", "a62e8ce850402689be814e47bd08c99b621bee9e0dbd369b862673d725861895"),
}
REVIEW_020_SHA256 = "4763d7bcd028d0cdbca2978276bb7acf32f63f5d575050014136877aee00e74a"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


class Sources:
    def __init__(self, runs, batch):
        self.root = runs / BATCHES[batch][0]
        index = (self.root / "RAW_INVENTORY.json").read_bytes()
        assert digest(index) == BATCHES[batch][1]
        self.files = {f["relative"].replace("\\", "/"): f for f in json.loads(index)["files"]}
        self.used = set()

    def data(self, path):
        name = path.relative_to(self.root).as_posix()
        raw = path.read_bytes()
        entry = self.files[name]
        assert len(raw) == entry["bytes"] and digest(raw) == entry["sha256"], name
        self.used.add(name)
        return raw

    def json(self, path):
        return json.loads(self.data(path))

    def linked(self, record):
        # Old manifests name the original Windows drive. Resolve the suffix
        # under the supplied archives root, then check both recorded digests.
        parts = PureWindowsPath(record["path"]).parts
        start = parts.index(self.root.name) + 1
        raw = self.data(self.root.joinpath(*parts[start:]))
        assert digest(raw) == record["sha256"] and len(raw) == record["bytes"]
        return raw


def saved_edit_scope(sources):
    old, run = sources["016"], sources["016R1"]
    freeze = run.json(run.root / "fixtures/FROZEN.json")
    scope = freeze["proven_protection_scope"]
    before_capture = json.loads(old.linked(freeze["original_material_views"]))
    before_bytes = old.linked(before_capture["survey"]["native"])
    front = before_capture["studio_frames"]["front"]
    width, height = front["resolution"]
    assert width == height and front["scale"] > 0
    camera = np.array(front["world_camera"])
    pixel_axes = camera[:3, :2] * np.array([width, -height]) / front["scale"]
    mapping = run.json(run.root / "presentation_002/private/BLIND_MAP.json")
    reports = []
    with np.load(io.BytesIO(old.linked(scope["data"])), allow_pickle=False) as masks, \
            np.load(io.BytesIO(before_bytes), allow_pickle=False) as before:
        target = masks["near_target_eye"]
        opposite = masks["protected_reference_eye"]
        assert target.sum() == scope["counts"]["near_target_eye"] and not np.any(target & opposite)
        before_world = before["vertices_world"]
        projected = (before_world - camera[:3, 3]) @ pixel_axes + np.array([width, height]) / 2
        pixel_residual = np.abs(projected - masks["projected_initial_xy"]).max()
        assert pixel_residual < 0.001
        for row in mapping["rows"]:
            if not row.get("anonymous_output"):
                continue
            label = row["label"]
            captured = run.json(run.root / f"presentation_002/private/public_file_reopens/{label}/RECEIPT.json")
            process = json.loads(run.linked(row["actual_public_file_reopen"]))
            assert captured["pid"] == process["pid"] and process["returncode"] == 0
            assert captured["input"] == row["anonymous_output"]
            # The separate reopen verifies the public file. The registered
            # capture renders the same saved geometry in the frozen camera.
            rendered = json.loads(run.linked(row["registered_readback"]))
            assert rendered["input"] == row["source"]
            assert rendered["survey"]["native"]["sha256"] == captured["survey"]["native"]["sha256"]
            assert (rendered["saved_deformation"]["evaluated"]["native"]["sha256"]
                    == captured["saved_deformation"]["evaluated"]["native"]["sha256"])
            for field in ("world_camera", "resolution", "scale"):
                assert front[field] == rendered["studio_frames"]["front"][field]
            run.linked(captured["input"])
            fields = {}
            for kind, rec in (("base", captured["survey"]["native"]),
                              ("evaluated", captured["saved_deformation"]["evaluated"]["native"])):
                with np.load(io.BytesIO(run.linked(rec)), allow_pickle=False) as after:
                    for k in ("source_ids", "poly_offsets", "loop_vertex_indices", "matrix_world"):
                        assert np.array_equal(before[k], after[k]), (label, kind, k)
                    delta = after["vertices_world"] - before_world
                    changed = np.any(delta != 0, axis=1)
                    pixel_shift = np.linalg.norm(delta @ pixel_axes, axis=1)
                    fields[kind] = {
                        "changed": int(changed.sum()),
                        "inside": int(np.count_nonzero(changed & target)),
                        "outside": int(np.count_nonzero(changed & ~target)),
                        "opposite_eye_among_outside": int(np.count_nonzero(changed & opposite)),
                        "max_front_vertex_displacement_px": {
                            "inside": float(pixel_shift[target].max()),
                            "outside": float(pixel_shift[~target].max()),
                            "opposite_eye": float(pixel_shift[opposite].max()),
                        },
                    }
            reports.append({
                "blind_number": label,
                "saved_blend_sha256": captured["input"]["sha256"],
                "source_vertices": len(target),
                **fields,
            })
    return {
        "scope": ("Pre-registered right-eye neighborhood. The opposite eye is a subset of outside. "
                  "The saved result is compared with its own initial mesh, without ideal target geometry."),
        "before_capture_sha256": freeze["original_material_views"]["sha256"],
        "frozen_scope_sha256": scope["data"]["sha256"],
        "front_resolution": [width, height],
        "max_before_projection_residual_px": float(pixel_residual),
        "saved_edits": reports,
    }

def depth_counts(rows):
    """Signed view depth on registered, jointly visible samples; preserve unresolved rows."""
    counts = dict(farther=0, equal=0, nearer=0, unresolved=0)
    representatives = {}
    seen = set()
    for row in rows:
        xy = tuple(row["pixel"])
        if len(xy) != 2 or xy in seen:
            raise ValueError("ambiguous registered pixel")
        seen.add(xy)
        if row["status"] == "unknown":
            counts["unresolved"] += 1
            continue
        if row["status"] != "paired_visible_main_surface":
            raise ValueError("unrecognized visibility")
        d = row["current_minus_reference_view_depth_m"]
        if not math.isfinite(d):
            raise ValueError("non-finite view depth")
        name = "equal"
        if d > 0:
            name = "farther"
        elif d < 0:
            name = "nearer"
        counts[name] += 1
        # Greatest absolute separation, then first row in the registered order.
        if name not in representatives or abs(d) > representatives[name][0]:
            representatives[name] = (abs(d), list(xy))
    return {**counts, "example_pixel": {key: value[1] for key, value in representatives.items()}}


def public_signals(sections):
    """Report visible changes only, using existing public facts and no private labels."""
    s, n = sections["surface"], sections["normals"]
    if s["paired_visible_main_surface_pixels"] == 0:
        return ["unknown"]
    changes = []
    if any(s["min_max_current_minus_reference_view_depth_m"]):
        changes.append("geometry")
    if n["pixels_with_different_authored_corner_values"]:
        changes.append("normals")
    levels = {
        (frame["surface"], frame["lighting"]): frame["median_display_luma_0_to_1"]
        for name in ("appearance", "lighting")
        for frame in sections[name]["frames"]
    }
    light_series = [(levels.get((surface, "current")), levels.get((surface, "reference")))
                    for surface in ("current", "reference")]
    if any(a is not None and b is not None and a != b for a, b in light_series):
        changes.append("light")
    return changes


def proposed_footprint(rows):
    """Union of the three current source vertices of each nonzero, same-face observation."""
    faces, candidates, visible_vertices = set(), set(), set()
    for r in rows:
        if r["status"] != "paired_visible_main_surface" or not r["same_native_triangle_corners"]:
            continue
        c = r["current"]
        visible_vertices.update(c["source_vertices"])
        if r["current_minus_reference_view_depth_m"] != 0:
            faces.add(c["source_triangle"])
            candidates.update(c["source_vertices"])
    return faces, candidates, visible_vertices


def one_edge_neighbors(data, vertices):
    """Add exactly one native polygon edge, excluding tessellation-only diagonals."""
    if not vertices:
        return set()
    loops = data["native_loop_vertices"]
    totals = data["native_polygon_loop_totals"]
    assert totals.sum() == len(loops) and np.all(totals >= 3)
    ends = np.cumsum(totals) - 1
    starts = ends - totals + 1
    following = np.roll(loops, -1)
    following[ends] = loops[starts]
    seed = np.fromiter(vertices, dtype=np.int64)
    neighbors = following[np.isin(loops, seed)]
    previous = loops[np.isin(following, seed)]
    return vertices.union(neighbors.tolist(), previous.tolist())


def score_mesh(path, sources, native, candidates, visible_vertices):
    values = {}
    fields = ("xyz", "world", "matrix", "triangles", "loops", "polygons",
              "native_loop_vertices", "native_polygon_loop_totals")
    for record in native["native_archives"]:
        prefix = "{:02d}_".format(record["subject_archive_index"])
        with np.load(io.BytesIO(sources.data(path / record["file"])), allow_pickle=False) as archive:
            values[record["role"]] = {k: archive[prefix + k] for k in fields}
    a, b = values["current"], values["reference"]
    # Source vertex identity, frame and array order must be shared. A quad may
    # tessellate differently, so verify per-ray source membership on each side.
    assert a["xyz"].shape == b["xyz"].shape
    for k in ("matrix", "native_loop_vertices", "native_polygon_loop_totals"):
        assert np.array_equal(a[k], b[k]), (path, k)
    expanded = one_edge_neighbors(a, candidates)
    for r in native["native_witnesses"]:
        if r["status"] != "paired_visible_main_surface":
            continue
        for role, data in values.items():
            ray = r[role]
            tri = ray["source_triangle"]
            assert data["triangles"][tri].tolist() == ray["source_vertices"]
            assert data["loops"][tri].tolist() == ray["source_corner_loops"]
            assert int(data["polygons"][tri]) == ray["source_polygon"]
    mask = np.any(a["xyz"] != b["xyz"], axis=1)
    assert np.array_equal(mask, np.any(a["world"] != b["world"], axis=1))
    ids = np.flatnonzero(mask)
    actual = set(ids.tolist())
    fingerprint = hashlib.sha256(ids.astype("<i8").tobytes())
    fingerprint.update((a["world"][ids] - b["world"][ids]).astype("<f8").tobytes())
    return {
        "subject_vertices": len(mask),
        "actually_changed_vertices": len(actual),
        "unique_sampled_face_vertices": len(visible_vertices),
        "nominated_vertices": len(candidates),
        "changed_and_nominated": len(actual & candidates),
        "unchanged_but_nominated": len(candidates - actual),
        "changed_not_nominated": len(actual - candidates),
        "changed_on_sampled_faces_not_nominated": len((actual & visible_vertices) - candidates),
        "changed_outside_sampled_faces": len(actual - visible_vertices),
        "fixed_one_edge_check": {
            "vertices": len(expanded),
            "changed_and_nominated": len(actual & expanded),
            "unchanged_but_nominated": len(expanded - actual),
            "changed_not_nominated": len(actual - expanded),
        },
        "changed_support_and_delta_sha256": fingerprint.hexdigest() if actual else None,
    }


def first_call(sources, slot):
    home = sources.root / "runtime/formal_001" / slot
    call, = (home / "evidence").glob("*/001/MCP_REQUEST.json")
    request = sources.json(call)
    cid = request["params"]["_meta"]["callId"]
    wire = sources.data(home / "app_protocol/RX.jsonl")
    matches = []
    for line in wire.splitlines():
        evt = json.loads(line)
        item = evt.get("params", {}).get("item", {})
        if evt.get("method") == "item/completed" and item.get("id") == cid:
            matches.append(item)
    item, = matches
    assert item["server"] == "eye_observation" and item["arguments"] == request["params"]["arguments"]
    text = item["result"]["content"][0]["text"].encode()
    body = sources.json(call.with_name("PUBLIC_RESULT.json"))
    assert body["status"] == "organized_observation" and compact(body) == text
    return call.parent, body


def sample(sources, spec):
    folder, body = first_call(sources, spec["id"])
    native = sources.json(folder / "NATIVE.json")
    rows = native["native_witnesses"]
    assert native["camera"] == spec["public"]["camera"]
    assert [r["pixel"] for r in rows] == spec["public"]["pixels"]
    atoms = {s["evidence"]: s["facts"] for s in body["sections"]}
    signals = public_signals(atoms)
    counts = depth_counts(rows)
    s = atoms["surface"]
    assert sum(counts[k] for k in ("farther", "equal", "nearer")) == s["paired_visible_main_surface_pixels"]
    assert counts["unresolved"] + s["paired_visible_main_surface_pixels"] == s["sampled_registered_pixels"]
    faces, candidates, sampled = proposed_footprint(rows)
    # No full coordinates are read until both the compact reply and the
    # source-membership-only candidate have been determined.
    vertex_score = None
    if s["paired_visible_main_surface_pixels"] > 0:
        vertex_score = score_mesh(folder, sources, native, candidates, sampled)
    for r in rows:
        if r["status"] == "paired_visible_main_surface":
            delta = r["current"]["depth_world"] - r["reference"]["depth_world"]
            assert r["current_minus_reference_view_depth_m"] == delta * native["world_unit_to_m"]
    surface_section, = [sec for sec in body["sections"] if sec["evidence"] == "surface"]
    return {
        "slot": spec["id"], "family": spec["family"], "case": spec["case"], "goal": spec["goal"],
        "current_blend_sha256": spec["public"]["current_blend"]["sha256"],
        "reference_blend_sha256": spec["public"]["reference_blend"]["sha256"],
        "registered": len(rows), "normalized_visible_signals": signals,
        "first_reply_source": folder.relative_to(sources.root).as_posix(),
        "surface_evidence_ref": surface_section["evidence_ref"], "native_rows_sha256": digest(compact(rows)),
        "summary": counts, "nominated_native_faces": len(faces),
        "added_bytes_in_existing_json_object": len(compact({"registered_view_depth_counts": counts})) - 1,
        "mesh_comparison": vertex_score,
    }


def archived_020(sources, by_case, prior_specs, reviewer):
    plan = sources.json(sources.root / "runtime/FORMAL_PLAN.json")
    traces = []
    review_bytes = reviewer.read_bytes()
    assert digest(review_bytes) == REVIEW_020_SHA256
    review = json.loads(review_bytes)["formal"]
    clocks = {p[arm]["slot"]: p[arm]["clocks_s"] for p in review["pairs"] for arm in "AB"}
    for spec in plan["slots"]:
        name = spec["id"]
        home = sources.root / "runtime/formal_001" / name
        folder, body = first_call(sources, name)
        native = sources.json(folder / "NATIVE.json")
        old = by_case[spec["case"]]
        assert old["family"] == spec["family"]
        assert old["native_rows_sha256"] == digest(compact(native["native_witnesses"]))
        assert spec["prompt"] == prior_specs[spec["case"]]["prompt"]
        assert old["current_blend_sha256"] == spec["public"]["current_blend"]["sha256"]
        assert old["reference_blend_sha256"] == spec["public"]["reference_blend"]["sha256"]
        assert old["summary"] == depth_counts(native["native_witnesses"])
        main = body["decision_evidence"]["main_skin_position"]
        main["registered_view_depth_counts"] = old["summary"]
        augmented_bytes = len(compact(body))
        del main["registered_view_depth_counts"]
        assert augmented_bytes - len(compact(body)) == old["added_bytes_in_existing_json_object"]
        protocol = home / "app_protocol"
        wire = sources.data(protocol / "RX.jsonl").splitlines(keepends=True)
        times = [json.loads(v) for v in sources.data(protocol / "RX_TIMES.jsonl").splitlines()]
        turn = sources.json(home / "turn_1/TURN.json")
        details, other_details = [], []
        wrong_text = None
        for line, tick in zip(wire, times, strict=True):
            assert len(line) == tick["bytes"]
            evt = json.loads(line)
            p = evt.get("params", {})
            if p.get("turnId") != turn["turn_id"] or evt.get("method") != "item/completed":
                continue
            item = p.get("item", {})
            sec = (tick["at_ns"] - turn["posted_ns"]) / 1e9
            if item.get("server") == "eye_observation":
                raw = item["result"]["content"][0]["text"].encode()
                b = json.loads(raw)
                if b["status"] == "snapshot_detail" and b["evidence"] == "surface":
                    details.append({"elapsed_s": sec, "text_bytes": len(raw), "rows": len(b["visible_source_samples"])})
                    assert depth_counts(b["visible_source_samples"]) == old["summary"]
                elif name == "s27" and b["status"] == "snapshot_detail":
                    other_details.append({"type": b["evidence"], "elapsed_s": sec, "text_bytes": len(raw)})
            if name == "s27" and item.get("phase") == "final_answer":
                wrong_text = "当前表面全部表现为比参照更远离登记相机" in item["text"]
        before = [r for r in details if r["elapsed_s"] < clocks[name]["first_decision"]]
        entry = {"slot": name, "arm": spec["arm"], "surface_details_before_first_decision": len(before),
                 "surface_details_total": len(details), "first_decision_s": clocks[name]["first_decision"]}
        if name == "s27":
            assert wrong_text and before
            entry["received_surface_details"] = details
            entry["actual_first_text_bytes"] = len(compact(body))
            entry["projected_first_text_bytes"] = augmented_bytes
            entry["original_quantity_error_confirmed"] = True
            entry["other_details"] = other_details
            entry["first_reply_s"] = clocks[name]["first_integrated"]
            entry["first_complete_decision_s"] = clocks[name]["complete"]
            entry["final_s"] = clocks[name]["final"]
        traces.append(entry)
    by_order = {}
    for order in ("AB", "BA"):
        gains = [p["A_minus_B_seconds"]["complete"] for p in review["pairs"] if p["run_order"] == order]
        by_order[order] = {"pairs": len(gains), "B_earlier": sum(v > 0 for v in gains), "median_A_minus_B": median(gains)}
    return {
        "matched_old_inputs_and_native_rows": len(traces),
        "new_geometry_conditions": 0,
        "sessions_with_surface_detail_before_first_decision": sum(
            bool(t["surface_details_before_first_decision"]) for t in traces),
        "s27": next(x for x in traces if x["slot"] == "s27"),
        "calls_by_session": traces,
        "pair_gain_seconds_by_order": by_order,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--output", type=Path, default=HERE / "RESULTS.json")
    args = parser.parse_args()
    sources = {key: Sources(args.runs, key) for key in BATCHES}
    records, old_specs = [], {}
    for key in ("018", "019"):
        src = sources[key]
        plan = src.json(src.root / "runtime/FORMAL_PLAN.json")
        specs = [s for s in plan["slots"] if s["arm"] == "B"]
        rows = [sample(src, spec) for spec in specs]
        # Apply closed fixture keys only after emission of predictions.
        if key == "018":
            adjudication = src.json(src.root / "runtime/formal_001/SCORED.json")
            conditions = {p["case"]: p["condition"] for p in adjudication["pairs"] if p["turn"] == 1}
        else:
            old_specs = {s["case"]: s for s in specs}
            conditions = plan["condition_by_case_private"]
        for row in rows:
            label = conditions[row["case"]]
            expected = {"normal": [], "hidden": ["unknown"], "mixed": ["geometry", "normals"]}.get(label, [label])
            row.update(batch=key, condition=label,
                       signals_match_injected_control=row["normalized_visible_signals"] == expected)
            records.append(row)
    by_case = {r["case"]: r for r in records}
    assert len(records) == len(by_case) == 22
    review = HERE.parent / "m6_plugin_eye_summary_order_020_review/CLIENT.json"
    checked = archived_020(sources["020"], by_case, old_specs, review)
    wind = saved_edit_scope(sources)
    shape_cases = [r for r in records if r["mesh_comparison"] and r["mesh_comparison"]["actually_changed_vertices"]]
    displacements = {(r["family"], r["mesh_comparison"]["changed_support_and_delta_sha256"]) for r in shape_cases}
    sizes = [r["added_bytes_in_existing_json_object"] for r in records]
    visible_counts = {k: sum(r["summary"][k] for r in records) for k in ("farther", "equal", "nearer", "unresolved")}
    output = {
        "design": ("Post-hoc read-only engineering audit. One first integrated candidate reply per 018/019 condition. "
                   "020 tests repeat identity and actual exposure. A null mesh comparison means no jointly visible skin."),
        "source_inventories": {
            k: {"run": folder, "sha256": sha, "members_rehashed_for_this_probe": len(sources[k].used)}
            for k, (folder, sha) in BATCHES.items()
        },
        "review_020_client_sha256": REVIEW_020_SHA256,
        "distinct_conditions": len(records),
        "observable_signals_match": sum(r["signals_match_injected_control"] for r in records),
        "observed_geometry_conditions": len(shape_cases),
        "distinct_subject_displacements": len(displacements),
        "counts_all_cases_including_reused_geometry": visible_counts,
        "added_json_bytes_min_median_max": [min(sizes), median(sizes), max(sizes)],
        "conditions_by_character": dict(Counter(r["family"] for r in records)),
        "cases": records,
        "reused_020": checked,
        "fengchi_before_after_scope": wind,
    }
    args.output.write_bytes((json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode())
    print("Cases:", len(records), "matching measured signals:", output["observable_signals_match"],
          "replayed 020 sessions:", checked["matched_old_inputs_and_native_rows"])
    for row in shape_cases:
        m = row["mesh_comparison"]
        print(row["family"], row["condition"], "changed/selected changed/selected unchanged:",
              m["actually_changed_vertices"], m["changed_and_nominated"], m["unchanged_but_nominated"],
              "one-edge check:", m["fixed_one_edge_check"])


if __name__ == "__main__":
    main()
