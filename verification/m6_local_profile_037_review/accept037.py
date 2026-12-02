"""Rebuild section measurements from the native meshes and bind them to the ordinary replies."""
from fractions import Fraction
from hashlib import sha1, sha256
from pathlib import Path
import json
import math
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_remaining_reach_036_review"))
from review import Wire, check_pin, git, read
from wind_section import section

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037")
PACKAGE = "verification/m6_plugin_refine_local_profile_037"
COMMIT = "c62485ee131c922bfce4f981b9109bd707e3994f"
SEALED = "76f25754db5b5b596544558385d3b030c47653ef33047ce6162668d74250b743"
BUILDS = {"stock": "4b9beb74dbd242d13b062c4d668a4da2336df4c5",
          "candidate_compact": "587f2c8a834b3124ec07922286b167f545c9079c"}
CASES = {"wind_live_open": ("wind", "light"), "wind_live_midgap": ("wind", "light"),
         "wind_archive_saved": ("wind", "subtle"), "face_archive_saved": ("face", "trial")}


def verify_seal():
    e = json.loads(git("show", f"{COMMIT}:{PACKAGE}/EVIDENCE.json"))
    assert git("merge-base", "--is-ancestor", e["parent"], COMMIT) == b""
    assert git("rev-parse", e["contract"]).strip() == b"339a6a4f18dbff7a6b9146fe07f3902631070f90"
    for item in e["source_files"]:
        assert check_pin(item).read_bytes() == git("show", f"{COMMIT}:{PACKAGE}/{item['relative']}")
    assert check_pin(e["inventory"]) == ROOT / "RAW_INVENTORY.json" and e["inventory"]["sha256"] == SEALED
    entries = read(ROOT / "RAW_INVENTORY.json")
    members = {}
    for item in entries["files"]:
        path = check_pin(item).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == (ROOT / item["relative"]).resolve()
        assert path not in members
        members[path] = item["sha256"]
    assert len(members) == entries["entries"] == 1462
    assert sum(i["bytes"] for i in entries["files"]) == entries["file_bytes"] == 508256958
    for item in e["primary_evidence"].values():
        assert check_pin(item).resolve() in members
    builds = {}
    for arm, commit in BUILDS.items():
        folder = ROOT / arm
        pack = read(folder / "PRODUCT.json")
        identity = pack["product"]["identity"]
        assert pack["commit"] == pack["product"]["commit"] == commit
        blobs = {}
        for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if row:
                info, name = row.split(b"\t", 1)
                blobs[name.decode()] = info.split()[2].decode()
        with tarfile.open(check_pin(pack["archive"])) as archive:
            for item in identity["source_files"]:
                name = item["path"]
                payload = archive.extractfile(name).read()
                assert sha256(payload).hexdigest() == item["sha256"]
                assert payload == (folder / "src" / name).read_bytes()
                assert sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest() == blobs[name]
        builds[arm] = {"sources": len(identity["source_files"]), "source_sha256": identity["source_sha256"]}
    return {"files": len(members), "bytes": entries["file_bytes"], "manifest_sha256": SEALED, "builds": builds}


def independent_sections():
    axes = read(ROOT / "intake/FROZEN.json")["axes"]
    results = {}
    for family, states in (("wind", ("before", "light", "subtle")),
                           ("face", ("before", "trial", "held_out_healthy"))):
        base = ROOT / "independent_capture_001" / family / "before"
        reg = read(base / "JOB.json")["registration"]
        directions = np.array([axes[family][key] for key in ("outward", "horizontal", "vertical")])
        assert np.array_equal(directions @ directions.T, np.eye(3)) and reg["units_m"] == 1
        allowed = set(reg["transition_vertices"])
        protected = set().union(*reg["hard_regions"].values())
        reg_face = reg["source_triangle"]
        results[family] = {}
        for state in states:
            public = state != "held_out_healthy"
            path = ROOT / ("independent_capture_001" if public else "private_scoring_001") / family / state
            with np.load(path / "NATIVE.npz") as bundle:
                world = bundle["world"] @ directions.T
                faces = bundle["triangles"]
                mats = bundle["material_slots"]
                if state == "before":
                    original = world.copy()
                    before_faces, before_mats = faces.copy(), mats.copy()
                    assert list(faces[reg_face]) == reg["source_vertices"]
                    weights = list(map(Fraction, reg["barycentric"]))
                    anchor = [sum((w * Fraction(float(v)) for w, v in zip(weights, col)), Fraction()) / sum(weights)
                              for col in world[faces[reg_face]].T]
                assert np.array_equal(faces, before_faces) and np.array_equal(mats, before_mats)
                moved = set(np.flatnonzero(np.any(world != original, axis=1)).tolist())
                if public:
                    assert moved <= allowed and not moved & protected
                entry = {"moved": len(moved), "registered_face": reg_face, "sections": {}}
                for axis, label in ((1, "horizontal"), (2, "vertical")):
                    for divisor in (4, 2):
                        radius = Fraction(str(reg["max_radius_m"])) / divisor
                        cut = section(world, faces, mats, anchor, axis, radius, reg_face, allowed, protected)
                        key = f"{label}_radius_div_{divisor}"
                        if cut["status"] != "sampled_subject_surface":
                            entry["sections"][key] = {"status": "unknown", "geometry_reason": cut["status"]}
                            continue
                        entry["sections"][key] = {"status": "measured", "center_sag_mm": cut["offset_from_endpoint_line_mm"],
                            "center_depth_m": cut["facing_world_x_m"][1],
                            "lowest_relative_height_mm": cut["lowest_on_profile"]["relative_height_mm"],
                            "lowest_offset_mm": cut["lowest_on_profile"]["offset_mm"],
                            "lowest_native_faces": cut["lowest_on_profile"]["native_faces"]}
                results[family][state] = entry
    return results


def close(a, b):
    assert math.isclose(a, b, rel_tol=0, abs_tol=0.000001), (a, b)


def check_rays():
    output = {}
    for name in ("wind_before", "wind_subtle", "wind_light", "face_before", "face_trial"):
        family, state = name.split("_")
        folder = ROOT / "independent_rays_001" / name
        reg = read(ROOT / "independent_capture_001" / family / state / "JOB.json")["registration"]
        job = read(folder / "JOB.json")
        capture = read(folder / "RAYS.json")
        closed = read(folder / "CLOSED.json")
        assert closed["exit_code"] == 0 and closed["pid"] == capture["pid"] and closed["source_unchanged"]
        gaps = []
        for request, ray in zip(job["queries"], capture["rays"], strict=True):
            assert all(ray[k] == v for k, v in request.items())
            assert ray["hit"] and ray["actual_object"] == reg["object_name"] and ray["actual_polygon"] in request["native_polygons"]
            gap = 1000 * math.dist(request["world"], ray["actual_world"])
            close(gap, ray["delta_position_mm"])
            gaps.append(gap)
        assert max(gaps) < 0.002
        output[name] = {"n": len(gaps), "max_error_mm": max(gaps)}
    assert sum(v["n"] for v in output.values()) == 318
    panel = read(ROOT / "ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json")
    width = 1000 * np.ptp(np.array(panel["foreground_mesh"]["world_vertices"])[:, 1])
    hits = {v["offset_mm"]: v["visible_top"] for v in panel["rays"]}
    assert 0.039 < width < 0.041 and set(hits) == {-3.5, -1.75, 0, 0.87, 1.75, 3.5}
    assert hits[0.87] == panel["foreground_mesh"]["name"] and hits[0.87] != hits[0]
    assert len({v for k, v in hits.items() if k != 0.87}) == 1
    return {"direct": output, "foreground_width_mm": width, "first_hits_by_offset_mm": hits}


def check_profile(probe, family, state, panel, geometry):
    assert probe["reference_target_depth_mm"] is None and probe["writes"] == 0 and probe["requests_further_edit"] is False
    assert probe["registered_triangle"] == geometry[family]["before"]["registered_face"]
    for name, detail in probe["sections"].items():
        before = geometry[family]["before"]["sections"][name]
        after = geometry[family][state]["sections"][name]
        if panel and name.startswith("horizontal"):
            assert detail["status"] == "unknown" and "center_sag_decrease_mm" not in detail
            assert all(detail[end]["reason"] == "foreign_first_layer" for end in ("before", "after"))
            continue
        if before["status"] == "unknown" or after["status"] == "unknown":
            assert detail["status"] == "unknown" and "center_sag_decrease_mm" not in detail
            continue
        assert detail["status"] == "measured"
        for key, independent in (("before", before), ("after", after)):
            for field in ("center_sag_mm", "lowest_relative_height_mm", "lowest_offset_mm"):
                close(detail[key][field], independent[field])
            assert detail[key]["lowest_source_triangle"] in independent["lowest_native_faces"]
        close(detail["center_sag_decrease_mm"], before["center_sag_mm"] - after["center_sag_mm"])
        close(detail["center_outward_motion_mm"], 1000 * (after["center_depth_m"] - before["center_depth_m"]))
        close(detail["lowest_relative_height_increase_mm"], after["lowest_relative_height_mm"] - before["lowest_relative_height_mm"])


def check_wire(seal, geometry):
    costs = {}
    limits = read(ROOT / "intake/FROZEN.json")["cost"]
    base = ROOT / "ordinary_profile"
    for case, (family, state) in CASES.items():
        folder = base / "candidate_verified" / case
        wire = Wire(folder)
        assert json.loads(wire.rx[1])["result"]["_meta"]["human_eye"]["source_sha256"] == seal["builds"]["candidate_compact"]["source_sha256"]
        live = "_live_" in case
        basic = wire.get("ORDINARY_REVIEW" if live else "ORDINARY_ARCHIVE_REVIEW")
        assert "local_profile" not in basic[0]
        costs[case] = []
        prior = None
        for name in ("OPT_IN_REVIEW", "REPEATED_OPT_IN_REVIEW"):
            result, elapsed, size, images = wire.get(name)
            probe = result["local_profile"]
            binding = probe["binding"]
            assert binding["preview_ref"] == result["preview_ref"] and not images
            if live:
                trial = wire.get("ACTUAL_LIGHT_PREVIEW")[0]
                assert binding["current_geometry_sha256"] == result["evaluated_geometry_sha256"] == trial["evaluated_geometry_sha256"]
                assert trial["preview_ref"] == result["preview_ref"] and binding["phase"] == "active_trial"
            else:
                assert result["read_only"] and binding["phase"] == "historical_selected_draft"
            check_profile(probe, family, state, case == "wind_live_midgap", geometry)
            if prior is not None:
                assert prior["sections"] == probe["sections"] and prior["binding"] == binding
            prior = probe
            delta = size - basic[2]
            assert delta <= limits["max_extra_reply_bytes"] and probe["wall_ns"] <= limits["max_additional_proof_ns"]
            costs[case].append({"complete_ms": elapsed / 1e6, "proof_ms": probe["wall_ns"] / 1e6,
                                "extra_bytes": delta, "wire_bytes": size})
        rejected = wire.get("STALE_PROFILE_REVIEW" if live else "REJECT_READ_ONLY_COMMIT")[0]
        assert rejected["status"] == "error" and not rejected["executed"] and "local_profile" not in rejected
        media = read(folder / "MEASURE_MEDIA_AUDIT.json")
        assert media["before"] == media["after"]
        endpoints = [("ACTUAL_TRIAL", "TRIAL_AFTER_READ"), ("ACTUAL_SOURCE", "SOURCE_AFTER_REVERT")] if live else [
            ("SAVED_INPUT_NATIVE", "SAVED_NATIVE_AFTER")]
        for first, second in endpoints:
            native = read(folder / (first + ".json"))["response"]
            assert native["status"] == "success" and native == read(folder / (second + ".json"))["response"]
        end = read(folder / "RESULT.json")["shutdown"]
        assert end["exit_code"] == 0 and end["process_reaped"] and end["released_port"] and end["source_unchanged"]
    wire = Wire(base / "baseline_001/wind_live_open")
    assert json.loads(wire.rx[1])["result"]["_meta"]["human_eye"]["source_sha256"] == seal["builds"]["stock"]["source_sha256"]
    for i, n in enumerate(("MATCHED_READ", "MATCHED_REPEAT")):
        result, elapsed, _, _ = wire.get(n)
        assert "local_profile" not in result
        row = costs["wind_live_open"][i]
        row["paired_old_ms"] = elapsed / 1e6
        row["added_to_old_ms"] = row["complete_ms"] - row["paired_old_ms"]
        gate = limits["max_additional_first_opt_in_wall_ns" if i == 0 else "max_additional_repeat_wall_ns"]
        assert row["added_to_old_ms"] <= gate / 1e6
    approved = base / "approved_reference"
    ref = read(approved / "RESULT.json")
    path = check_pin(ref["stock_receipt"])
    old = Wire(path.parent).get(path.stem)[0]
    current = Wire(approved).get("APPROVED_REFERENCE_MEASURE")[0]
    for field in ("target_depth_mm", "reference", "points", "evaluated_geometry_sha256"):
        assert old[field] == current[field]
    return {"ordinary": costs, "trusted_reference_point_rows": len(current["points"])}


def analytical_controls():
    data = read(ROOT / "numeric_product_001/RESULT.json")["synthetic"]
    expected = {"plane_is_zero": 0, "tilt_is_zero": 0, "unchanged_geometry_no_normal_shading_assumption": 0,
                "whole_patch_lift_is_not_shape_change": 0, "center_raises_its_own_chord": 0.3,
                "endpoint_motion_recomputes_chord": -1 / 30, "signed_center_crosses_original_chord": 0.8,
                "submargin_shape_change_is_uncertain": 0.005}
    missing = {"narrow_foreground_between_landmark_rays", "first_skin_at_equal_depth_is_unknown",
               "distinct_within_depth_error_is_unknown", "same_object_duplicate_is_unknown",
               "source_protection_terminates_section", "source_material_change_along_section_is_unknown",
               "lateral_sightline_drift_is_not_same_material", "missing_first_layer_capture_has_no_depth"}
    assert set(data) == set(expected) | missing
    for name, value in expected.items():
        probe = data[name]["sections"]["horizontal_radius_div_2"]
        close(value, probe["center_sag_decrease_mm"])
        if abs(value) <= 0.008:
            assert probe["shape_change"] == "within_error"
        else:
            assert probe["shape_change"] == ("shallower_at_center" if value > 0 else "deeper_at_center")
    for name in missing:
        probe = data[name].get("sections", {}).get("horizontal_radius_div_2", data[name])
        assert probe["status"] == "unknown" and "center_sag_decrease_mm" not in probe
    return {"known_analytical_changes_mm": expected, "unknown_horizontal_sections": sorted(missing)}


def saved_wind_checks():
    root = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1")
    pack = root / "runtime/primary_002"
    index = root / "RAW_INVENTORY.json"
    assert sha256(index.read_bytes()).hexdigest() == "2431b56bbc0b83281ae56577212a56ec2ae605a1bfd2f94672527aa146f6213b"
    pins = {i["relative"].replace("\\", "/"): i for i in read(index)["files"]}
    for name in ("LIGHT.json", "SUBTLE.json", "ordinary/TX.jsonl", "ordinary/RX.jsonl"):
        assert check_pin(pins["runtime/primary_002/" + name]) == pack / name
    tx = {msg["id"]: msg for msg in map(json.loads, (pack / "ordinary/TX.jsonl").read_bytes().splitlines()) if "id" in msg}
    rx = {msg["id"]: msg for msg in map(json.loads, (pack / "ordinary/RX.jsonl").read_bytes().splitlines())}
    results = {}
    for dose, case in (("light", "wind_live_open"), ("subtle", "wind_archive_saved")):
        old = read(pack / (dose.upper() + ".json"))["review"]
        calls = [i for i, msg in tx.items() if msg.get("params", {}).get("arguments", {}).get("op") == "review"
                 and msg["params"]["arguments"]["preview_ref"] == old["preview_ref"]]
        assert any(not rx[i]["result"]["isError"] and json.loads(rx[i]["result"]["content"][0]["text"]) == old for i in calls)
        observed = Wire(ROOT / "ordinary_profile/candidate_verified" / case).get("OPT_IN_REVIEW")[0]
        assert old["evaluated_geometry_sha256"] == observed["local_profile"]["binding"]["current_geometry_sha256"]
        c = old["checks"]
        assert not any(c["hard_position_changes"].values()) and c["outside_support_changes"] == 0
        assert c["contact_and_face_orientation"]["status"] == "pass" and c["authored_corner_normals_unchanged"]
        results[dose] = {k: c[k] for k in ("hard_position_changes", "outside_support_changes", "actual_changed_vertices",
                               "unchanged_position_changed_corner_normals", "max_evaluated_normal_delta_deg_on_fixed_positions")}
        results[dose]["scope"] = "Actual endpoints. Corner normals at fixed positions include positions inside the permitted region."
    return results


def selection(geometry):
    def observed(family, state, name):
        return geometry[family][state]["sections"][name]["center_sag_mm"]
    key = "horizontal_radius_div_2"
    margin = 0.008
    controls = []
    for lower, upper, correct in ((0.20, 0.40, "subtle"), (0.04, 0.10, "light")):
        eligible = {}
        for state in ("before", "subtle", "light"):
            depth = observed("wind", state, key)
            eligible[state] = {"center_below_chord_mm": depth, "inside_test_band_with_margin": lower <= depth - margin and depth + margin <= upper}
        assert [s for s, v in eligible.items() if v["inside_test_band_with_margin"]] == [correct]
        controls.append({"fixture_band_mm": [lower, upper], "decisions": eligible})
    healthy = {key: observed("face", "held_out_healthy", key) for key in ("vertical_radius_div_2", "vertical_radius_div_4")}
    assert all(value < 0 for value in healthy.values())
    return {"tests": controls, "conservative_guard_mm": margin, "prior_wind_safety_receipts": saved_wind_checks(),
            "healthy_face_vertical_center_below_chord_mm": healthy,
            "meaning": "Constructed numerical editing instruction for a future selection test. No anatomical target or user preference was inferred."}


def main():
    seal = verify_seal()
    geometry = independent_sections()
    result = {"scope": "Offline independent reconstruction. No new Blender operation, model call or production write.",
              "delivery": COMMIT, "integrity": seal, "geometry": geometry, "rays": check_rays(),
              "wire": check_wire(seal, geometry), "analytic_controls": analytical_controls(), "planning_control": selection(geometry)}
    (HERE / "RESULTS.json").write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode())
    print("Verified", seal["files"], "files. Raw per-case reconstructions and costs are in RESULTS.json.")


if __name__ == "__main__":
    main()
