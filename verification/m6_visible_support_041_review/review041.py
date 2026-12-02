"""Independent checks from the sealed 041 files. No Blender, model or product writes."""
from fractions import Fraction
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_occluded_face_040_review"))
from review040 import check_pin, compare_normals, digest, git, read, section, survey, wire
from photos import compose
from pixels import pixel_check

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-OCCLUDED-FACE-040") / "engineering"
RUN = ROOT / "engineering/candidate_001"
COMMIT = "521c8d9f5c6a09fc9bc6ac9b145cdcbb1c141110"
PRODUCT = "51ec9456fa736a6e520dfdedf0bacfa5be3fa341"
PREVIOUS = "cc2e54e3f08aad316b4455a6ab7424b4dfbf843d"
FOLDER = "verification/m6_plugin_refine_visible_support_041"


def inventory():
    e = json.loads(git("show", f"{COMMIT}:{FOLDER}/EVIDENCE.json"))
    assert e["parent"] == PREVIOUS
    assert git("rev-parse", COMMIT + "^").decode().strip() == PRODUCT
    assert git("merge-base", "--is-ancestor", PREVIOUS, PRODUCT) == b""
    assert git("rev-parse", e["contract"]).decode().strip() == read(ROOT / "intake/FROZEN.json")["contract_blob"]
    for src in e["source_files"]:
        assert check_pin(src).read_bytes() == git("show", f"{COMMIT}:{FOLDER}/{src['relative']}")
    manifest = check_pin(e["inventory"])
    assert digest(manifest) == "17ee5bbbaa44b5c4a3908759c977c6794e6d69f4dbb2701732d3a3620babd3d3"
    index = read(manifest)
    seen = set()
    for item in index["files"]:
        file = check_pin(item).resolve()
        assert file == (ROOT / item["relative"]).resolve() and file.is_relative_to(ROOT.resolve()) and file not in seen
        seen.add(file)
    assert len(seen) == index["entries"] == 2262
    assert sum(item["bytes"] for item in index["files"]) == index["file_bytes"] == 964793804
    for item in e["primary_evidence"].values():
        assert check_pin(item).resolve() in seen
    ids = {}
    for arm, commit in (("stock", "ec6fc5aae1b78155a55936e7b96c47f2b503f63c"), ("candidate", PRODUCT)):
        meta = read(ROOT / arm / "PRODUCT.json")
        identity = meta["product"]["identity"]
        assert meta["commit"] == meta["product"]["commit"] == commit
        blobs = {}
        for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if row:
                pre, name = row.split(b"\t", 1)
                blobs[name.decode()] = pre.split()[-1].decode()
        with tarfile.open(check_pin(meta["archive"])) as archive:
            for src in identity["source_files"]:
                name = src["path"]
                data = archive.extractfile(name).read()
                assert data == (ROOT / arm / "src" / name).read_bytes()
                assert sha256(data).hexdigest() == src["sha256"]
                assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == blobs[name]
        ids[arm] = {"sha256": identity["source_sha256"], "source_count": len(identity["source_files"])}
    return {"raw_files": len(seen), "bytes": index["file_bytes"], "sha256": digest(manifest), "sources": ids}


def ordinary(source):
    result = {}
    for f in sorted(RUN.glob("*/CASE.json")):
        leaf = f.parent
        rows = wire(leaf, source)
        statuses = [body.get("status") for _, _, body, _, _ in rows]
        positive = [row for row in rows if row[2].get("status") == "previewed"]
        key = leaf.name
        saved = key in ("wind_open_subtle", "wind_open_light", "face_open_subtle", "face_behind_subtle")
        reverted = key in ("wind_behind_subtle", "wind_still_subtle")
        assert ("saved" in statuses) == saved and ("reverted" in statuses) == reverted
        assert len(positive) == int(saved or reverted)
        assert len(list((leaf / "delivery").glob("*.blend"))) == int(saved)
        if key.startswith("wind_") and positive:
            plan = next(r[2] for r in rows if r[2].get("status") == "visible_lift_plan")
            assert plan["read_only"] and not plan["trial_attempt_consumed"] and not plan["wrote_shape_key"]
            assert positive[0][1] == plan["next_actions"]["preview_visible_only"]["arguments"]
            assert positive[0][2]["visible_support"]["plan_ref"] == plan["plan_ref"]
            assert "no_repair" in statuses[:statuses.index("visible_lift_plan")]
            assert not any(r[4] for r in rows[:rows.index(positive[0])+1] if r[0] == "view_preview")
        if saved:
            receipt = next(r[2] for r in rows if r[2].get("status") == "saved")
            assert digest(next((leaf / "delivery").glob("*.blend"))) == receipt["saved_sha256"]
            assert read(leaf / "INDEPENDENT_REOPEN.json")["result"]["verified"]
        if key.startswith("face_") and saved:
            old = PRIOR / "candidate_001" / key
            with np.load(old / "cold_scene/NATIVE.npz") as a, np.load(leaf / "cold_scene/NATIVE.npz") as b:
                for field in a.files:
                    assert np.array_equal(a[field], b[field]), field
            old_images = {p.name: digest(p) for p in (old / "official_png").glob("*.png")}
            new_images = {p.name: digest(p) for p in (leaf / "official_png").glob("*.png")}
            assert len(new_images) == 6 and new_images == old_images
        if not positive:
            assert "error" in statuses and statuses[-1] == "unknown"
        result[key] = {"calls": len(rows), "saved": saved, "reverted": reverted, "trial": bool(positive),
                       "wall_s": read(f)["wall_ns"]/1e9}
    assert len(result) == 10
    return result


def wind(dose):
    leaf = RUN / f"wind_open_{dose}"
    old = PRIOR / "baseline_controls_001" / leaf.name
    reg = read(leaf / "LIVE_PROFILE_039.json")["local_refine"]["registration"]
    body = read(leaf / "EXPLICIT_PARTIAL_PREVIEW.json")["body"]
    support, profile = body["visible_support"], body["local_profile"]
    assert support["target_depth_mm"] is None and profile["reference_target_depth_mm"] is None
    assert support["preview_ref"] == profile["binding"]["preview_ref"] == body["preview_ref"]
    assert profile["binding"]["phase"] == "active_trial"
    review = read(leaf / "ORDINARY_REVIEW.json")["body"]["checks"]
    guard = review["contact_and_face_orientation"]
    assert guard["status"] == "pass" and guard["contacts"]["completed"]
    assert not any(guard["contacts"][k] for k in ("new_penetration_count","new_boundary_touch_count","unknown_pair_count"))
    assert guard["flips"]["checked"] == 132 and guard["flips"]["fail_count"] == guard["flips"]["unknown_count"] == 0
    native = read(leaf / "cold_scene/NATIVE_REOPEN.json")
    assert native["key_exercise"]["restored_geometry_exact"] and native["key_exercise"]["restored_value"] == 1
    assert native["key_exercise"]["reopened_initial_value"] == 1 and native["key_exercise"]["disabled_value_used"] == 0
    assert native["pid"] != read(leaf / "OWNER_EXIT.json")["pid"]
    with np.load(leaf / "NATIVE_BEFORE.npz") as base, np.load(old / "cold_scene/NATIVE.npz") as full, np.load(
        leaf / "NATIVE_TRIAL.npz") as live, np.load(leaf / "cold_scene/NATIVE.npz") as clean:
        for k in ("triangles", "matrix"):
            assert all(np.array_equal(base[k], a[k]) for a in (full, live, clean))
        for k in ("world", "local"):
            assert np.array_equal(live[k], clean[k])
        mesh, faces, matrix = base["local"], base["triangles"], base["matrix"]
        assert np.array_equal(clean["native_base"], mesh)
        assert np.array_equal(clean["shape_key_0"], mesh) and np.array_equal(clean["shape_key_1"], clean["local"])
        old_moved = (mesh != full["local"]).any(axis=1)
        new_moved = (mesh != clean["local"]).any(axis=1)
        cover = survey(mesh, matrix, faces, old_moved, reg)
        ambiguous = set(cover["unresolved_pairs"]) | set(cover["covered"])
        for group in (cover["covered"], cover["unresolved_pairs"]):
            for competitors in group.values():
                ambiguous.update(competitors)
        pins = np.unique(faces[sorted(ambiguous)])
        assert pins.tolist() == support["fixed_vertices"]
        expected = full["local"].copy()
        expected[pins] = mesh[pins]
        assert np.array_equal(expected, clean["local"]) and new_moved.sum() == 57 and old_moved.sum() == 59
        released = np.flatnonzero(old_moved & ~new_moved)
        assert released.tolist() == [27779,27796] == support["suppressed_vertices"]
        checks = [survey(points, matrix, faces, new_moved, reg) for points in (mesh, clean["local"])]
        assert all(c["tested_faces"] == 132 and not c["covered"] and not c["unresolved_pairs"] for c in checks)
        hard = set().union(*reg["hard_regions"].values())
        writable = set(reg["transition_vertices"])
        assert not hard.intersection(np.flatnonzero(new_moved)) and not set(np.flatnonzero(new_moved)).difference(writable)
        source = reg["source_vertices"]
        weights = list(map(Fraction, reg["barycentric"]))
        def center(world):
            return [sum(w*Fraction(n) for w,n in zip(weights, col))/sum(weights) for col in world[source].T]
        anchor = center(base["world"])
        delta = np.asarray(center(clean["world"]), dtype=float)-np.asarray(anchor, dtype=float)
        center_mm = float(np.linalg.norm(delta)*1000)
        assert abs(center_mm-support["registered_center"]["displacement_mm"]) < 1e-7
        sag = {}
        for divisor in (2,4):
            actual = profile["sections"][f"horizontal_radius_div_{divisor}"]
            assert profile["sections"][f"vertical_radius_div_{divisor}"]["status"] == "unknown"
            values = []
            for geom in (base["world"], full["world"], clean["world"]):
                row = section(geom, faces, clean["material_slots"], anchor, 1, Fraction(str(reg["max_radius_m"]))/divisor,
                              reg["source_triangle"], writable, hard)
                assert row["status"] == "sampled_subject_surface"
                values.append(float(row["offset_from_endpoint_line_mm"]))
            assert abs(values[0]-actual["before"]["center_sag_mm"]) < 1e-6
            assert abs(values[2]-actual["after"]["center_sag_mm"]) < 1e-6
            assert abs(values[2]-values[1]) <= 0.008
            sag[str(actual["full_width_mm"])] = {"source":values[0], "former":values[1], "new":values[2]}
        boundary = np.isin(faces, released).any(axis=1)
        assert boundary.sum() == 17
        angle = compare_normals(faces,base["world"],full["world"],clean["world"],boundary)
        color = pixel_check(ROOT, dose, faces, [a["world"] for a in (base,full,clean)], reg, sorted(ambiguous), boundary)
        return {"native_points": len(mesh), "moved": int(new_moved.sum()), "fixed": pins.tolist(), "released": released.tolist(),
                "visible_faces_per_endpoint": [v["tested_faces"] for v in checks],
                "protected": {k:len(v) for k,v in reg["hard_regions"].items()}, "center_mm":center_mm,
                "profiles_mm": sag, "normals": angle, "attributed_color_changes":color, "saved_sha":native["input"]["sha256"],
                "actual_contact_pairs_tested": guard["contacts"]["narrow_pairs"]}


def guard_wires(source):
    result = {}
    for name in ("stale_002","before_pictures_001","retained_001"):
        leaf = ROOT / "engineering" / name
        rows = wire(leaf, source)
        seq = [(op,b.get("status")) for op, _, b, _, _ in rows]
        assert ("commit","saved") not in seq and not list((leaf/"delivery").glob("*.blend"))
        assert ("verify_delivery","unknown") in seq and ("commit","error") in seq
        if name == "stale_002":
            assert seq[2:6] == [("plan_visible_lift","visible_lift_plan")]*4 and seq.count(("preview","error")) == 4
        if name == "before_pictures_001":
            assert ("view_preview","preview_view") not in seq and seq[-1] == ("revert","reverted")
        if name == "retained_001":
            assert ("view_preview","preview_view") in seq and seq.count(("commit","error")) == 2
        result[name] = seq
    return result


def main():
    meta = inventory()
    arms = ordinary(meta["sources"]["candidate"]["sha256"])
    profiles = {d:wind(d) for d in ("subtle","light")}
    inter = {}
    with np.load(RUN/"wind_open_subtle/cold_scene/NATIVE.npz") as subtle, np.load(RUN/"wind_open_light/cold_scene/NATIVE.npz") as light:
        moved = np.flatnonzero(np.any(subtle["local"] != light["local"],axis=1))
        assert len(moved) == 57 and np.array_equal(subtle["native_base"],light["native_base"])
        inter["different_native_points"] = len(moved)
    for width in ("3.5","7.0"):
        s = profiles["subtle"]["profiles_mm"][width]
        l = profiles["light"]["profiles_mm"][width]
        assert s["source"] == l["source"]
        inter[width] = {"source_to_light_shallower_mm":s["source"]-l["new"], "subtle_to_light_shallower_mm":s["new"]-l["new"]}
    guards = guard_wires(meta["sources"]["candidate"]["sha256"])
    photos = compose()
    p = ROOT.with_name(ROOT.name + "-REVIEW") / "INDEPENDENT_041.json"
    p.write_text(json.dumps({"integrity":meta,"ordinary":arms,"safety_wires":guards,"wind":profiles,
                             "between_separately_saved_doses":inter,"images":photos},ensure_ascii=False,
                            indent=2)+"\n",encoding="utf-8",newline="\n")
    print(p, digest(p))


if __name__ == "__main__":
    main()
