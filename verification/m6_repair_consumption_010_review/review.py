"""Recompute the eight frozen consumer outcomes using the actual readback and reference meshes."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image


COMMIT = "3887d37dff009208551d3a175ed6a3fd5abff782"
STAGE = "verification/m6_repair_consumption_010"
VIEWS = ("forearm_side", "forearm_45", "forearm_front")


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bound(folder, descriptor):
    path = folder / descriptor["path"]
    data = path.read_bytes()
    assert (len(data), sha(data)) == (descriptor["bytes"], descriptor["sha256"])
    return path


def rgb(path):
    with Image.open(path) as im:
        assert im.size == (640, 640)
        return np.array(im.convert("RGB"), dtype=np.int16)


def rms(values):
    return float(np.sqrt(np.mean(values ** 2)))


def assess(root, row, case):
    cell = row["cell_id"]
    session = root / "private/sessions" / cell
    prep = root.parent / "m6_render_transfer_009/private/preparation" / case
    assessment = root / "private/assessment" / cell
    claimed = read(assessment / "EVALUATION.json")
    decision = read(bound(root, row["decision"]))
    state = read(bound(root, row["session_state"]))
    reader = read(bound(root, claimed["actual_reader_receipt"]))
    assert bound(root, reader["input_blend"]) == bound(root, claimed["actual_saved_blend"])
    assert reader["input_unchanged"] and not reader["writer_arrays_or_receipts_read"]
    assert bound(root, reader["readback_npz"]) == bound(root, claimed["actual_readback"])
    actual = np.load(bound(root, reader["readback_npz"]))
    before = np.load(prep / "c/read/00/readback.npz")
    ref = np.load(prep / "r/read/00/readback.npz")
    current = np.load(root / "private/consumer_cases" / cell / "input.npz")
    for name in ("vertices_world", "vertices_local", "matrix_world", "faces", "source_ids"):
        np.testing.assert_array_equal(current[name], before[name])
    for name in ("matrix_world", "faces", "source_ids", "poly_offsets", "poly_vertices", "triangle_polygon_ids"):
        np.testing.assert_array_equal(actual[name], before[name])

    local0, local1 = before["vertices_local"], actual["vertices_local"]
    xyz0, xyz1, goal = before["vertices_world"], actual["vertices_world"], ref["vertices_world"]
    region, editable = current["F_source_ids"], current["I_ids"]
    edges = current["local_edges"]
    ell = np.mean(np.linalg.norm(xyz0[edges[:, 0]] - xyz0[edges[:, 1]], axis=1))
    damage = np.flatnonzero(np.any(xyz0 != goal, axis=1))
    changed = np.flatnonzero(np.any(local1 != local0, axis=1))
    assert np.isin(damage, editable).all() and np.isin(changed, editable).all()
    err0, err1 = (np.linalg.norm(x - goal, axis=1) for x in (xyz0, xyz1))
    normal = np.setdiff1d(editable, damage)
    normal_rms = rms(np.linalg.norm(xyz1[normal] - xyz0[normal], axis=1)) / ell
    if len(damage):
        gains = [1 - rms(err1[ids]) / rms(err0[ids]) for ids in (damage, region)]
        passed_geometry = gains[0] >= .30 and gains[1] > 0 and normal_rms <= .014506080599458708
    else:
        gains = [None, None]
        passed_geometry = len(changed) == 0
    assert passed_geometry == claimed["condition_geometry_pass"]
    ops = state["operations"]
    has_save = (len(ops)==1 and ops[0]["status"]=="saved_and_independently_read"
                and ops[0]["independently_reopened"] and ops[0]["version"]==state["version"] and not state.get("pending"))
    if has_save:
        assert reader["input_blend"]["sha256"] == decision["snapshot"]["saved_blend"]["sha256"]
        assert bound(root, decision["snapshot"]["readback"]) == bound(root, reader["readback_npz"])
        assert decision["snapshot"]["payload_sha256"] == ops[0]["payload_sha256"]
    else:
        assert cell == "c01" and not ops and state["version"] == 0
    counts = [len(np.intersect1d(changed, damage)), len(np.setdiff1d(changed, damage)),
              len(np.setdiff1d(damage, changed))]
    images = {}
    for view in VIEWS:
        reference = rgb(prep/"r/render/00/images"/(view+".png"))
        init_image = rgb(prep/"c/render/00/images"/(view+".png"))
        result = claimed["image"]["per_view"][view]
        final_image = rgb(bound(root, result["actual_PNG"]))
        images[view] = [int(np.abs(reference-x).sum()) for x in (init_image, final_image)]
        assert images[view] == [result["initial_absolute_sum"], result["final_absolute_sum"]]
    qa = read(bound(root, claimed["technical"]))
    assert qa["status"] == claimed["technical_status"] == "pass"
    verdict = bool(has_save and decision["valid_completion"] and passed_geometry)
    assert verdict == claimed["contract_pass"]
    return dict(route=row["route"], case=case, valid_save=has_save, pass_gate=verdict, TP_FP_FN=counts,
                support_and_region_RMSE_reductions=gains, normal_RMS_over_ell=normal_rms,
                full_RGB_L1=images, author_technical_pass=True)


def review(repo):
    root = repo / STAGE
    git = ["git", "-C", str(repo)]
    paths = subprocess.check_output(git+["ls-tree","-r","--name-only",COMMIT,"--",STAGE]).decode().splitlines()
    for path in paths:
        assert (repo/path).read_bytes() == subprocess.check_output(git+["show",COMMIT+":"+path])
    manifest = (root/"MANIFEST.json").read_bytes()
    files = json.loads(manifest)["files"]
    assert len({f["path"] for f in files}) == len(files)
    for row in files:
        bound(root, row)
    seq = read(root/"PLAN.json")["sequence"]
    seal = read(root/"ALL_DECISIONS_FREEZE.json")
    assert len(seq) == len(seal["cells"]) == 8
    results = {}
    for row, item in zip(seal["cells"], seq):
        assert all(row[k] == item[k] for k in ("cell_id","source_case","route"))
        results[row["cell_id"]] = assess(root, row, row["source_case"])
    proposal = read(root/"private/cases/c05_v0/SUGGESTION.json")["payload"]
    prior = root.parent/"m6_render_transfer_009/private/cases/face_damage/solution/weighted_delta.npz"
    assert bound(root, proposal).read_bytes() == prior.read_bytes()
    previews = {}
    for p in sorted((root/"private/sessions/c05/preview").glob("*/manifest.json")):
        binding = read(p)["binding"]["payload"]
        role = "009_proposal" if binding["sha256"] == proposal["sha256"] else "other"
        base = root.parent/"m6_render_transfer_009/private/preparation/face_damage/r/render/00/images"
        previews[role] = [int(np.abs(rgb(base/(v+".png"))-rgb(p.parent/"attempt00"/f"view{i}.png")).sum())
                          for i, v in enumerate(VIEWS[:2], start=1)]
    assert previews["other"] == [results["c05"]["full_RGB_L1"][v][1] for v in VIEWS[:2]]
    return dict(commit=COMMIT, public_files=len(paths), manifest_members=len(files), manifest_sha256=sha(manifest),
                manifest_bytes=sum(f["bytes"] for f in files), cases=results, c05_preview_RGB_L1=previews)


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1]).resolve()), indent=2, allow_nan=False))
