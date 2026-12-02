"""Independently re-read the 040 wire, saved endpoints, registered rays, and a conditional mask."""
from base64 import b64decode
from collections import Counter
from fractions import Fraction as F
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
import tarfile

import numpy as np

from visible_support import coefficients, survey

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_remaining_reach_036_review"))
from review import check_pin, digest, git, read
from wind_section import section

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OCCLUDED-FACE-040")
BASE = ROOT / "engineering"
FOLDER = "verification/m6_plugin_refine_occluded_face_040"
START = "0207d9ed42bba621088ea881fe875386b820dc13"
DELIVERY = "cc2e54e3f08aad316b4455a6ab7424b4dfbf843d"
ARM = {"stock": "194ea4812286e86ad79eb484a83a737e4d4c16ea",
       "candidate": "ec6fc5aae1b78155a55936e7b96c47f2b503f63c"}
INVENTORY = "091541cbdde4b95c8ab813504880af6430edac4271aec931447484a5424ba9e3"


def integrity():
    e = json.loads(git("show", f"{DELIVERY}:{FOLDER}/EVIDENCE.json"))
    assert e["parent"] == START and git("merge-base", "--is-ancestor", START, DELIVERY) == b""
    assert git("rev-parse", DELIVERY + "^").decode().strip() == ARM["candidate"]
    frozen = read(ROOT / "intake/FROZEN.json")
    assert git("rev-parse", e["contract"]).decode().strip() == frozen["blob"] == "5f9b1cdfbd07fad972f100eccca78edf9fda5a59"
    for v in e["source_files"]:
        assert check_pin(v).read_bytes() == git("show", f"{DELIVERY}:{FOLDER}/{v['relative']}")
    manifest = check_pin(e["inventory"])
    assert manifest == ROOT / "RAW_INVENTORY.json" and digest(manifest) == INVENTORY
    index = read(manifest)
    seen = set()
    for item in index["files"]:
        p = check_pin(item).resolve()
        assert p == (ROOT / item["relative"]).resolve() and p.is_relative_to(ROOT.resolve()) and p not in seen
        seen.add(p)
    assert len(seen) == index["entries"] == 2602
    assert sum(v["bytes"] for v in index["files"]) == index["file_bytes"]
    for pin in e["primary_evidence"].values():
        assert check_pin(pin).resolve() in seen
    pins = {}
    for arm, commit in ARM.items():
        source = ROOT / arm
        metadata = read(source / "PRODUCT.json")
        assert metadata["commit"] == metadata["product"]["commit"] == commit
        identity = metadata["product"]["identity"]
        tree = {}
        for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if row:
                pre, name = row.split(b"\t", 1)
                tree[name.decode()] = pre.split()[2].decode()
        with tarfile.open(check_pin(metadata["archive"])) as archive:
            for item in identity["source_files"]:
                name = item["path"]
                data = archive.extractfile(name).read()
                assert data == (source / "src" / name).read_bytes()
                assert sha256(data).hexdigest() == item["sha256"]
                assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == tree[name]
        pins[arm] = {"commit": commit, "loaded_sha256": identity["source_sha256"], "files": len(identity["source_files"])}
    return {"manifest": INVENTORY, "files": len(seen), "bytes": index["file_bytes"], "sources": pins}


def wire(leaf, sha):
    path = leaf / "production"
    tx, rx = ((path / n).read_bytes().splitlines(keepends=True) for n in ("TX.jsonl", "RX.jsonl"))
    rows = []
    for request, reply in zip(tx, rx, strict=True):
        q, r = json.loads(request), json.loads(reply)
        i = q["id"]
        assert i == r["id"]
        clock = read(path / f"{i:03d}_CLOCK.json")
        assert (len(request), len(reply)) == (clock["tx_bytes"], clock["rx_bytes"])
        assert 0 < clock["start_ns"] <= clock["received_ns"]
        if q["method"] == "initialize":
            assert r["result"]["_meta"]["human_eye"]["source_sha256"] == sha
            continue
        assert q["method"] == "tools/call"
        args = q["params"]["arguments"]
        blocks = r["result"]["content"]
        body = json.loads(blocks[0]["text"])
        images = [sha256(b64decode(b["data"], validate=True)).hexdigest() for b in blocks if b["type"] == "image"]
        if images:
            assert images == [im["sha256"] for im in sorted(body["images"], key=lambda v: v["content_index"])]
        rows.append((args.get("op"), args, body, r["result"]["isError"], images))
    closed, owner = read(path / "CLOSED.json"), read(leaf / "OWNER_EXIT.json")
    assert closed["reader_closed"] and not closed["forced"] and closed["exit_code"] == 0
    assert owner["process_reaped"] and owner["released_port"] and owner["source_unchanged"] and owner["exit_code"] == 0
    return rows


def geometry(leaf, saved):
    with np.load(leaf / "NATIVE_FIXTURE_BASE.npz") as base, np.load(leaf / "NATIVE_TRIAL.npz") as trial:
        for k in ("triangles", "matrix"):
            assert np.array_equal(base[k], trial[k])
        moved = np.flatnonzero(np.any(base["local"] != trial["local"], axis=1))
        config = read(leaf / "LIVE_PROFILE_039.json")["local_refine"]["registration"]
        assert not set(moved).difference(config["transition_vertices"]) and not set(moved).intersection(
            set().union(*config["hard_regions"].values()))
        if saved:
            with np.load(leaf / "cold_scene/NATIVE.npz") as cold:
                for k in ("local", "matrix", "triangles", "world"):
                    assert np.array_equal(cold[k], trial[k])
            native = read(leaf / "cold_scene/NATIVE_REOPEN.json")
            assert native["key_exercise"]["restored_geometry_exact"] and native["pid"] != read(leaf / "OWNER_EXIT.json")["pid"]
            assert read(leaf / "INDEPENDENT_REOPEN.json")["result"]["verified"]
        else:
            assert len(moved) == 0
    return len(moved)


def plate_proof(leaf, family):
    fx = read(ROOT / "intake/PANELS.json")["cases"][family]["conditions"]["front"]
    weights = list(map(F, fx["material_weights"]))
    d = tuple(map(F, fx["registered_ray"]["direction_world"]))
    axis = int(np.argmax(np.abs(d)))
    def project(v):
        return tuple(v[k] - v[axis] * d[k] / d[axis] for k in range(3) if k != axis)
    positions = []
    for tag, src in (("BEFORE", "NATIVE_FIXTURE_BASE.npz"), ("AFTER", "cold_scene/NATIVE.npz")):
        actual = read(leaf / f"FIRST_LAYER_{tag}.json")
        hits = actual["rays"]
        assert hits["panel_midpoint"]["hit_owner"] == actual["plate_name"]
        assert hits["anchor"]["hit_owner"] == actual["source_object"]
        assert all(row["hit_owner"] != actual["plate_name"] for k, row in hits.items() if k.startswith("native_corner_"))
        panel = [tuple(map(F, x)) for x in actual["plate_world"]]
        with np.load(leaf / src) as mesh:
            ids = mesh["triangles"][fx["skin_face"]].tolist()
            assert ids == fx["skin_face_vertices"] and fx["skin_face"] != fx["registered_face"]
            corners = [tuple(map(F, point)) for point in mesh["world"][ids]]
        screen = [project(v) for v in corners]
        quad = [project(v) for v in panel]
        assert all(min(coefficients(screen, q)) > 0 for q in quad)
        point = tuple(sum(w * x for w, x in zip(weights, col)) for col in zip(*corners))
        assert any(min(coefficients([quad[k] for k in t], project(point))) >= 0 for t in ((0, 1, 2), (0, 2, 3)))
        assert len({v[axis] for v in panel}) == 1 and (point[axis] - panel[0][axis]) / d[axis] > 0
        positions.append(point)
    mm = float((positions[1][axis] - positions[0][axis]) * 1000)
    assert abs(mm - {"wind": .209200, "face": .168069}[family]) < 1e-6
    return {"face": fx["skin_face"], "held_material_point_outward_mm": mm}


def ordinary(arms):
    out = {}
    for b in sorted((BASE / "candidate_001").iterdir()):
        if not b.is_dir():
            continue
        family, condition, strength = b.name.split("_")
        baseline = {"front": "baseline_front_001", "still": "baseline_still_001"}.get(condition, "baseline_controls_001")
        case = {}
        for arm, leaf in (("stock", BASE / baseline / b.name), ("candidate", b)):
            rows = wire(leaf, arms[arm]["loaded_sha256"])
            saved = arm == "stock" or family == "face" and condition in ("open", "behind")
            preview = rows[2]
            assert preview[0] == "preview" and preview[2] == read(leaf / "ACTUAL_PREVIEW.json")["body"]
            moved = geometry(leaf, saved)
            row = {"saved": saved, "vertices_moved": moved, "calls": len(rows),
                   "wall_seconds": read(leaf / "CASE.json")["wall_ns"] / 1e9}
            files = list((leaf / "delivery").glob("*.blend"))
            if saved:
                assert preview[2]["status"] == "previewed" and moved == preview[2]["affected_control_vertices"] > 0
                coverage, submit = rows[-2], rows[-1]
                assert coverage[0] == "review" and coverage[2]["checks"]["status"] == "pass"
                assert submit[0] == "commit" and submit[2]["status"] == "saved" and not submit[3]
                assert preview[2]["preview_ref"] == submit[2]["preview_ref"] and coverage[2]["review_ref"] == submit[2]["review_ref"]
                assert len(files) == 1 and digest(files[0]) == submit[2]["saved_sha256"]
                imgs, = [r[4] for r in rows if r[0] == "view_preview"]
                assert len(imgs) == 6 and Counter(imgs) == Counter(digest(path) for path in (leaf / "official_png").glob("*.png"))
                row["images"] = imgs
                if condition == "front":
                    row["front_check"] = plate_proof(leaf, family)
            else:
                assert preview[2]["status"] == "no_repair" and not preview[2]["transiently_written"]
                assert not preview[2]["wrote_shape_key"] and not files
            if arm == "candidate":
                visibility = preview[2]["deformation_visibility"]
                pb = visibility["before"]
                assert pb["incomplete_reason"] is None and sum(pb["work"][k] for k in (
                    "cleared_faces", "occluded_faces", "unknown_faces")) == pb["coverage"]["changed_faces"]
                if saved:
                    assert pb["status"] == visibility["after"]["status"] == "clear"
                    assert row["images"] == case["stock"]["images"]
                    with np.load(leaf / "NATIVE_TRIAL.npz") as c, np.load(BASE / baseline / b.name / "NATIVE_TRIAL.npz") as a:
                        assert all(np.array_equal(c[k], a[k]) for k in c.files)
                else:
                    assert pb["status"] == "occluded" and visibility["phase"] == "before_write"
                    expected = "other_surface" if condition == "front" else "same_object"
                    assert expected in pb["confirmed_blockers"] and visibility["moved_vertex_count"] == case["stock"]["vertices_moved"]
                    if condition == "front":
                        assert [r[0] for r in rows[3:]] == ["view_preview", "review", "commit", "preview", "verify_delivery"]
                        assert all(r[3] for r in rows[3:6]) and rows[6][2]["status"] == "no_repair" and rows[7][2]["saved"] is False
                    else:
                        assert pb["work"]["occluded_faces"] == 3 and pb["work"]["unknown_faces"] == 0
                row["before_visibility"] = {k: pb["work"][k] for k in ("occluded_faces", "unknown_faces", "cleared_faces", "exact_pairs", "box_rows")}
            case[arm] = row
        out[b.name] = case
    assert len(out) == 8
    life = read(BASE / "lifecycle_001/RESULT.json")
    assert life["same_key_base_and_coordinates"] and life["same_operation_absent"] and len(life["rejected_in_place"]) == 2
    assert read(BASE / "diagnostics_001/RESULT.json")["unchanged"]
    controls = read(ROOT / "intake/TRANSACTION_CONTROL_001.json")
    assert set(controls["checks"]) == {"pre_write_occlusion", "post_write_unselected_rollback", "post_write_selected_rollback"}
    return out


def compare_normals(faces, before, original, projected, mask):
    def normals(world):
        t = world[faces[mask]]
        return np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    def maximum(a, b):
        assert np.all(np.linalg.norm(a, axis=1) > 0) and np.all(np.linalg.norm(b, axis=1) > 0)
        angles = np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), (a*b).sum(axis=1))
        return float(np.rad2deg(angles).max())
    base, ordinary, pinned = map(normals, (before, original, projected))
    return {"faces": int(mask.sum()), "ordinary_vs_base_deg": maximum(base, ordinary),
            "pinned_vs_base_deg": maximum(base, pinned), "pinned_vs_ordinary_deg": maximum(ordinary, pinned)}


def hypothetical(strength):
    leaf = BASE / "baseline_controls_001" / f"wind_open_{strength}"
    reg = read(leaf / "LIVE_PROFILE_039.json")["local_refine"]["registration"]
    with np.load(leaf / "NATIVE_FIXTURE_BASE.npz") as base, np.load(leaf / "cold_scene/NATIVE.npz") as saved:
        before, original, matrix, faces = base["local"], saved["local"], saved["matrix"], saved["triangles"]
        assert np.array_equal(faces, base["triangles"]) and np.array_equal(matrix, base["matrix"])
        moved = (before != original).any(axis=1)
        initial = survey(before, matrix, faces, moved, reg)
        # Freeze BOTH participants before using the trial as a source of displacements.
        pairs = [*initial["covered"].items(), *initial["unresolved_pairs"].items()]
        pin_faces = {i for i, _ in pairs} | {j for _, others in pairs for j in others}
        pin = np.unique(faces[sorted(pin_faces)])
        candidate = original.copy()
        candidate[pin] = before[pin]
        remaining = (candidate != before).any(axis=1)
        assert not set(pin).intersection(reg["source_vertices"])
        assert np.array_equal(candidate[pin], before[pin])
        changed_border = (moved & ~remaining)[faces].any(axis=1)
        after_proof = survey(original, matrix, faces, moved, reg)
        pre_partial = survey(before, matrix, faces, remaining, reg)
        post_partial = survey(candidate, matrix, faces, remaining, reg)
        assert not any(v[k] for v in (pre_partial, post_partial) for k in ("covered", "unresolved_pairs"))
        native_before, native_after = base["world"], saved["world"]
        hypothetical_world = native_after.copy()
        hypothetical_world[pin] = native_before[pin]
        assert np.array_equal(hypothetical_world, candidate.astype(float) @ matrix[:3, :3].T + matrix[:3, 3])
        hard = set().union(*reg["hard_regions"].values())
        covered_faces = set(initial["covered"])
        foreground_faces = {j for _, neighbors in pairs for j in neighbors}
        editable = set(reg["transition_vertices"])
        front_vertices = set(map(int, faces[sorted(foreground_faces)].flat))
        assert set(map(int, faces[sorted(covered_faces)].flat)) <= editable
        assert not (front_vertices & editable) and not moved[sorted(front_vertices)].any()
        assert not hard.intersection(np.flatnonzero(remaining)) and set(np.flatnonzero(remaining)) <= set(reg["transition_vertices"])
        weights = list(map(F, reg["barycentric"]))
        source = reg["source_vertices"]
        anchor = [sum(w*F(n) for w, n in zip(weights, col))/sum(weights) for col in native_before[source].T]
        def horizontal(world, divisor):
            cut = section(world, faces, saved["material_slots"], anchor, 1, F(str(reg["max_radius_m"]))/divisor,
                          reg["source_triangle"], set(reg["transition_vertices"]), hard)
            assert cut["status"] == "sampled_subject_surface"
            return cut["offset_from_endpoint_line_mm"]
        profiles = {}
        result = read(leaf / "ORDINARY_REVIEW.json")["body"]["local_profile"]
        for divisor in (2, 4):
            key = f"horizontal_radius_div_{divisor}"
            sag = [horizontal(w, divisor) for w in (native_before, native_after, hypothetical_world)]
            for idx, tag in enumerate(("before", "after")):
                assert abs(sag[idx] - result["sections"][key][tag]["center_sag_mm"]) < 1e-6
            profiles[key] = {"base_original_masked_mm": sag, "masked_minus_original_mm": sag[2]-sag[1],
                             "within_reported_comparison_uncertainty": abs(sag[2]-sag[1]) <= result["comparison_uncertainty_mm"]}
        native_displacement = (native_after[source, 0]-native_before[source, 0]) * 1000
        angle = compare_normals(faces, native_before, native_after, hypothetical_world, changed_border)
        return {"before": initial, "ordinary_endpoint": after_proof, "pinned_before": pre_partial, "pinned_endpoint": post_partial,
                "fixed_faces_including_cover_and_uncertain_boundary": sorted(pin_faces),
                "all_cover_and_uncertain_competitor_vertices_outside_original_scope": sorted(front_vertices),
                "their_existing_hard_regions": {k: sorted(front_vertices.intersection(v)) for k,v in reg["hard_regions"].items()},
                "fixed_vertices": pin.tolist(), "originally_moving_now_fixed": np.flatnonzero(moved & ~remaining).tolist(),
                "moved_before_after_mask": [int(moved.sum()), int(remaining.sum())], "registered_face": reg["source_triangle"],
                "registered_face_unchanged_from_original_stroke": True,
                "center_outward_mm": float(sum(w*F(x) for w,x in zip(weights,native_displacement))/sum(weights)),
                "horizontal_sections": profiles, "profile_comparison_uncertainty_mm": result["comparison_uncertainty_mm"],
                "boundary_face_normals": angle, "over_all_originally_changing_faces": compare_normals(
                    faces, native_before, native_after, hypothetical_world, moved[faces].any(axis=1))}


def first_layer():
    result = {}
    root = ROOT / "independent/wind_first_hit_002"
    pids = []
    for which in ("before", "subtle", "light"):
        v = read(root / which / "RAY.json")
        assert v["target_row"] == 49991 and v["reported_blocker_row"] == 49994
        assert not set(v["target_vertices"]) & set(v["blocker_vertices"])
        assert v["first_native_polygon"] == v["blocker_polygon"] != v["target_polygon"]
        dx = (v["first_hit_world"][0] - v["material_point_world"][0]) * 1000
        assert dx == v["actual_gap_mm"] and dx > .002
        host = read(root / "RESULT.json")["stages"][which]["host"]
        assert host["exit_code"] == 0 and host["source_unchanged"]
        pids.append(host["pid"])
        result[which] = dx
    assert len(set(pids)) == 3
    fixed = read(ROOT / "independent/WIND_OPEN_NATIVE_OVERLAP.json")["fixed_material"]
    weights = list(map(F, fixed["before_weights"]["rational"]))
    assert sum(weights) == 1 and min(weights) > 0
    leaf = BASE / "baseline_controls_001/wind_open_subtle"
    points = []
    for file in ("NATIVE_FIXTURE_BASE.npz", "cold_scene/NATIVE.npz"):
        with np.load(leaf / file) as endpoint:
            ids = endpoint["triangles"][49991]
            points.append(sum(w * F(float(x)) for w, x in zip(weights, endpoint["world"][ids, 0])))
    change = float(1000*(points[1]-points[0]))
    assert abs(change-fixed["outward_motion_mm"]) < 1e-9
    return {"depth_separation_mm": result, "same_material_point_outward_mm": change, "reopen_pids": pids}


def main():
    hashes = integrity()
    out = {"scope": "sealed ordinary 040 runs and independent numerical feasibility; no new Blender trial",
           "integrity": hashes, "ordinary": ordinary(hashes["sources"]), "native_self_overlap": first_layer(),
           "offline_frozen_vertices": {s: hypothetical(s) for s in ("subtle", "light")}}
    (HERE / "RESULTS.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                       encoding="utf-8", newline="\n")
    print("040 independent review complete")


if __name__ == "__main__":
    main()
