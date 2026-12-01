"""Independently inspect the 021 source, wire replies, original 017 controls and delivered Blender copy."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_preview_review"))
from check_saved_contacts import compare, load_quality
from replay import ARCHIVE, IMPLEMENTATION, WIRE, dump, load, sha

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021")
COMMIT = "d59f8178eac250aa550e3fd2ca78bef2991e0d0b"
BASE = "a566bb5b3b023cc4cea5188fc498f74fb6e04258"
INVENTORY = "9806b75b43225d2c93309490f207c1442379681addff4274a5437062a6f38ec5"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")


def check_source():
    index = ROOT / "RAW_INVENTORY.json"
    assert sha(index) == INVENTORY
    members = load(index)["files"]
    assert len({row["relative"] for row in members}) == len(members) == 956
    for row in members:
        file = (ROOT / row["relative"]).resolve(strict=True)
        assert file.is_relative_to(ROOT) and file == Path(row["path"])
        assert file.stat().st_size == row["bytes"] and sha(file) == row["sha256"], file
    def git(*args):
        return subprocess.check_output(["git", "-C", str(IMPLEMENTATION), *args])
    tracked = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    assert len(tracked) == 10
    for name in tracked:
        assert name.startswith("verification/m6_plugin_local_refine_entry_021/")
        assert git("show", COMMIT + ":" + name) == (IMPLEMENTATION / name).read_bytes(), name
    rebuild = load(ROOT / "candidate/PATCH_REPRODUCTION.json")
    patch = IMPLEMENTATION / "verification/m6_plugin_local_refine_entry_021/PRODUCT.patch"
    assert rebuild["base"] == BASE and sha(patch) == rebuild["patch_sha256"]
    files = rebuild["exact_candidate_manifest"]
    assert len(files) == 155
    for name, digest in files.items():
        for directory in ("src", "recreated_002"):
            assert sha(ROOT / "candidate" / directory / name) == digest, name
    return {"inventory_sha256": INVENTORY, "verified_raw_files": len(members),
            "raw_bytes": sum(x["bytes"] for x in members), "git_files": len(tracked),
            "verified_candidate_files": len(files), "commit": COMMIT}


def wire(directory):
    def read_wire(name):
        rows = [json.loads(line) for line in (directory / (name + ".jsonl")).read_bytes().splitlines()]
        ids = [r["id"] for r in rows if "id" in r]
        assert len(set(ids)) == len(ids)
        return {row["id"]: row for row in rows if "id" in row}
    tx, rx = read_wire("TX"), read_wire("RX")
    assert tx.keys() == rx.keys()
    return {i: (tx[i], rx[i]["result"]) for i in tx}


def content(reply):
    return json.loads(reply["content"][0]["text"])


def wire_review():
    primary = ROOT / "runtime/primary_003"
    calls = wire(primary / "ordinary")
    on = {t["name"]: t for t in calls[2][1]["tools"]}
    off = {t["name"]: t for t in wire(primary / "ordinary_disabled")[2][1]["tools"]}
    assert len(off) == 6 and on.pop("human_eye_local_refine") and off == on
    snapshots = []
    for i in (3, 18):
        req, reply = calls[i]
        assert req["params"]["name"] == "human_eye_scene_observe"
        frame, = content(reply)["frames"]
        img, = [item for item in reply["content"] if item["type"] == "image"]
        raw = base64.b64decode(img["data"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == frame["image_sha256"]
        with Image.open(io.BytesIO(raw)) as decoded:
            snapshots.append({"size": decoded.size, "view": frame["view_name"],
                              "span_mm": 1000 * frame["pose"]["view_span_m"],
                              "camera_target_m": frame["pose"]["target_world_m"],
                              "source_vertices_framed": frame["pose"]["target_vertices_checked"]})
    plain_reviews = []
    for i in (10, 12, 17):
        request, reply = calls[i]
        assert request["params"]["arguments"]["op"] == "review" and not reply["isError"]
        assert [x["type"] for x in reply["content"]] == ["text"]
        plain_reviews.append(content(reply))
    assert plain_reviews[1]["evaluated_geometry_sha256"] == plain_reviews[2]["evaluated_geometry_sha256"]
    assert content(calls[11][1])["shape_key_coordinate_sha256"] == content(calls[16][1])["shape_key_coordinate_sha256"]
    assert content(calls[15][1])["base_evaluated_geometry_exact"]
    for i, reason in ((13, "review_is_not_for_this_preview"), (14, "external_edit")):
        assert calls[i][1]["isError"] and reason in content(calls[i][1])["error"]
    saved = content(calls[19][1])
    retry_request, retry_result = wire(primary / "ordinary_reconnect")[2]
    assert calls[19][0]["params"] == retry_request["params"] and saved == content(retry_result)
    assert saved["review_ref"] == plain_reviews[-1]["review_ref"]
    assert saved["saved_sha256"] == sha(Path(saved["path"]))
    assert list((primary / "delivery").glob("*.blend")) == [Path(saved["path"])]
    negatives = {}
    for case, state in (("contact_fail_001", "fail"), ("contact_unknown_001", "unknown")):
        directory = ROOT / "runtime" / case
        tool = wire(directory / "ordinary")
        rows = [(req["params"]["arguments"]["op"], reply) for req, reply in tool.values()
                if req.get("params", {}).get("name") == "human_eye_local_refine"]
        ops = {op:reply for op,reply in rows}
        checks = content(ops["review"])["checks"]
        counts = checks["contact_and_face_orientation"]["contacts"]
        assert checks["status"] == state
        assert ops["commit"]["isError"] and ("required_checks_" + state) in content(ops["commit"])["error"]
        assert content(ops["revert"])["base_evaluated_geometry_exact"] and not list((directory / "delivery").glob("*.blend"))
        negatives[case] = {"rejected": True, "new_crossings_or_overlap": counts["new_penetration_count"],
                           "unknown_pairs": counts["unknown_pair_count"]}
    assert negatives["contact_fail_001"]["new_crossings_or_overlap"] == 1
    assert negatives["contact_unknown_001"]["unknown_pairs"] == 2
    timing = load(primary / "RESULT.json")
    return {"original_tools": len(off), "additional_tool": "human_eye_local_refine",
            "geometry_reviews_text_only": len(plain_reviews), "ordinary_images": snapshots,
            "repeated_subtle_stroke_identical": True, "wrong_review_and_external_edit_refused": True,
            "retry_returned_same_file": True, "save_reply_reopen_state": saved["reopen"], "negative_controls": negatives,
            "primary_wall_s": (timing["ended_ns"]-timing["started_ns"])/1e9}


def arrays(path):
    with np.load(path, allow_pickle=False) as packet:
        return {k: packet[k] for k in packet.files}


def geometry():
    src = ROOT / "candidate/src"
    sys.path.insert(0, str(src))
    from human_eye_plugin import local_refine_contact as candidate
    assert Path(candidate.__file__).resolve() == src / "human_eye_plugin/local_refine_contact.py"
    previous = load(HERE.parent / "m6_refine_preview_review/ARCHIVED_CONTACTS.json")
    def snapshot_017(slot):
        packet = ARCHIVE / WIRE / slot / "NATIVE_EVALUATED.npz"
        assert sha(packet) == previous["inputs_sha256"][packet.relative_to(ARCHIVE).as_posix()]
        z = arrays(packet)
        mesh = candidate._geometry(z["points"].astype(np.float64), z["matrix_world"], z["native_triangles"],
                                   z["triangle_loops"], z["native_polygons"])
        return {"meshes": {("object","Fengchi"):mesh}, "issues": [], "mode": "VIEWPORT", "ignored_non_surfaces": {},
                "vertex_count": len(z["points"]), "triangle_count": len(z["native_triangles"])}
    historical = {}
    baseline = snapshot_017("003")
    for slot in ("004","012"):
        expected = previous["previews"][slot]
        result = candidate.verify(baseline, snapshot_017(slot), "Fengchi")
        c = result["contacts"]
        assert result["status"] == "fail" and c["completed"] and c["unknown_pair_count"] == 0
        def key(p):
            return tuple(sorted((int(f[0]), tuple(sorted(f[1]))) for f in p))
        expected_keys = {key(pair) for pair in expected["new_pairs"]}
        recovered = {key([(m["polygon"], m["vertices"]) for m in sample["triangles"]])
                     for sample in c["examples"]["new_penetration"] if sample["after"] == "transverse_crossing"}
        assert recovered == expected_keys and len(recovered) == c["new_penetration_count"]
        historical[slot] = {"status": result["status"], "same_named_crossings": len(recovered),
                            "candidate_endpoint_verifier_only": True}
    a, b = [arrays(ROOT / "fixture" / folder / "EVALUATED.npz") for folder in ("before_002","delivery_003")]
    quality, _ = load_quality(IMPLEMENTATION)
    exact = compare(quality, a, b)
    assert exact["status"] == "pass" and exact["before"]["pair_domain"] == exact["after"]["pair_domain"] == 7035033
    assert exact["original_extra_pair_count"] == exact["after_extra_pair_count"] == 3
    assert exact["new_pairs"] == exact["changed_relations"] == exact["face_normal_dot_nonpositive"] == []
    assert sum(x["unaccounted_domain_pairs"] for x in (exact["before"],exact["after"])) == 0
    reg = load(ROOT / "fixture/REGISTRATION.json")
    stable = set(a) - {"points", "evaluated_corner_normals"}
    assert all(a[k].tobytes() == b[k].tobytes() for k in stable)
    moved = (a["points"] != b["points"]).any(axis=1)
    allowed = np.zeros(len(moved), dtype=bool)
    allowed[reg["transition_vertices"]] = True
    guards = {label: len(ids) for label,ids in reg["hard_regions"].items()}
    for ids in reg["hard_regions"].values():
        assert a["points"][ids].tobytes() == b["points"][ids].tobytes()
    assert not moved[~allowed].any()
    matrix = a["matrix_world"][:3,:3]
    displacement = (b["points"].astype(float) - a["points"]) @ matrix.T
    max_mm = np.linalg.norm(displacement,axis=1).max()*reg["units_m"]*1000
    corners = np.zeros(len(a["evaluated_corner_normals"]), dtype=np.int32)
    corners[a["triangle_loops"]] = a["native_triangles"]
    n0, n1 = [z["evaluated_corner_normals"].astype(float) for z in (a,b)]
    updated = (n0 != n1).any(axis=1)
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(n0,n1),axis=1), (n0*n1).sum(axis=1)))
    fixed = updated & ~moved[corners]
    outside = updated & ~allowed[corners]
    assert len(set(corners[fixed])) == 23 and outside.sum() == 4
    assert moved.sum() == 59 and exact["affected_triangles"] == 138
    assert abs(max_mm-.2481096) < 0.000001
    tri = a["points"][a["native_triangles"][reg["source_triangle"]]].astype(float) @ matrix.T
    normal = np.cross(tri[1]-tri[0],tri[2]-tri[0])
    normal /= np.linalg.norm(normal)
    outward = np.array(reg["view_direction_outward"], dtype=float)
    angle = np.degrees(np.arccos(np.clip(np.dot(normal,outward)/(np.linalg.norm(normal)*np.linalg.norm(outward)),-1,1)))
    anchor_mm = np.array(reg["barycentric"]) @ displacement[reg["source_vertices"]] * reg["units_m"] * 1000
    normal_mm = float(anchor_mm @ normal)
    return {"archived_017_negative_controls": historical, "character_vertices": len(moved),
            "protected_vertices": guards, "permitted_vertices": int(allowed.sum()), "changed_vertices": int(moved.sum()),
            "peak_mm": float(max_mm), "affected_triangles": exact["affected_triangles"], "pair_domain": exact["before"]["pair_domain"],
            "retained_contacts": exact["after_extra_pair_count"], "new_contacts": len(exact["new_pairs"]),
            "new_degenerate": exact["new_degenerate_affected"], "reversed": exact["face_normal_dot_nonpositive"],
            "stationary_vertices_with_normal_change": len(set(corners[fixed])), "peak_stationary_angle_deg": float(angles[fixed].max()),
            "outside_corners_with_normal_change": int(outside.sum()), "peak_outside_angle_deg": float(angles[outside].max()),
            "registered_outward_vs_anchor_triangle_normal_deg": float(angle),
            "anchor_displacement_mm": float(np.linalg.norm(anchor_mm)), "anchor_signed_normal_mm": normal_mm,
            "anchor_tangential_mm": float(np.linalg.norm(anchor_mm-normal_mm*normal))}


def pictures():
    reports = {}
    before, after = [load(ROOT / "fixture" / folder / "NATIVE_REOPEN.json") for folder in ("before_002","delivery_003")]
    for view in ("front","target_angle","portrait"):
        left,right = [x["views"][view] for x in (before,after)]
        for k in ("world_camera","scale","resolution","target_crop","style"):
            assert left[k] == right[k], (view,k)
        board = np.array(Image.open(ROOT / "fixture/delivery_003" / (view+"_comparison.png")).convert("RGB"))[36:]
        images = []
        for record in (left,right):
            with Image.open(record["image"]["path"]) as image:
                image = image.convert("RGB")
                if view != "portrait":
                    image = image.crop(tuple(record["target_crop"]))
                images.append(np.array(image))
        assert np.array_equal(board,np.concatenate(images,axis=1))
        reports[view] = {"changed_pixels": int((images[0]!=images[1]).any(axis=2).sum()),
                         "pixels_per_side": int(np.prod(images[0].shape[:2]))}
    return reports


def reopen():
    saved = next((ROOT / "runtime/primary_003/delivery").glob("*.blend"))
    initial = sha(saved)
    with tempfile.TemporaryDirectory(prefix="m6_021_independent_") as private:
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        for k in ("TEMP","TMP","BLENDER_USER_CONFIG","BLENDER_USER_DATAFILES","BLENDER_USER_SCRIPTS"):
            env[k] = private
        result = subprocess.run([str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",str(saved),
                                 "--python-exit-code","21","--python",str(HERE / "reopen.py"),"--",str(ROOT)],
                                cwd=private,env=env,capture_output=True,timeout=90,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert result.returncode == 0, (result.stdout[-2000:],result.stderr[-1000:])
    match, = [s for s in result.stdout.splitlines() if s.startswith(b"M6_REVIEW_REOPEN ")]
    assert sha(saved) == initial
    return {**json.loads(match.split(b" ",1)[1]), "saved_sha256":initial, "exit_code":result.returncode}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    dump(output, {"source":check_source(), "wire":wire_review(), "geometry":geometry(), "comparison_boards":pictures(),
                  "independent_fresh_reopen":reopen()})
