"""Review the fixed 008 author tree and the original disk readbacks from 007/008."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image


COMMIT = "f2fdaeebf459a13796de73f24878bb858a363c4a"
STAGE = "verification/m6_render_response_008"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def main(repo):
    batch = repo / STAGE
    prior = batch.parent / "m6_calibration_transfer_007"
    git = ["git", "-C", str(repo)]
    output = subprocess.check_output(git + ["ls-tree", "-r", "--name-only", COMMIT, "--", STAGE])
    public = output.decode().splitlines()
    for path in public:
        assert (repo / path).read_bytes() == subprocess.check_output(git + ["show", COMMIT + ":" + path])
    manifest = (batch / "MANIFEST.json").read_bytes()
    rows = json.loads(manifest)["files"]
    assert len({row["path"] for row in rows}) == len(rows)
    for row in rows:
        data = (batch / row["path"]).read_bytes()
        assert (len(data), digest(data)) == (row["bytes"], row["sha256"])

    initial = np.load(prior / "private/input/current.npz")
    target = np.load(prior / "private/scoring_input/target.npz")
    clean = np.load(prior / "private/construction/p0/readback.npz")["vertices_world"]
    np.testing.assert_array_equal(clean, target["clean_vertices_world"])
    final_dir = batch / "private/f/final/batch_attempts"
    receipt = read(final_dir / "read00/receipt.json")
    for key in ("input_blend", "readback_npz"):
        assert digest(Path(receipt[key]["path"]).read_bytes()) == receipt[key]["sha256"]
    after = np.load(final_dir / "read00/readback.npz")
    delta = np.load(batch / "private/optimized_solution/weighted_delta.npz")
    ids = delta["source_ids"]
    inverse = np.linalg.inv(initial["matrix_world"])
    local = initial["vertices_local"].copy()
    desired = initial["vertices_world"][ids] + delta["displacements_world"]
    local[ids] = desired @ inverse[:3, :3].T + inverse[:3, 3]
    np.testing.assert_array_equal(local, after["vertices_local"])
    for key in ("matrix_world", "faces", "source_ids", "poly_offsets", "poly_vertices", "triangle_polygon_ids"):
        np.testing.assert_array_equal(initial[key], after[key])
    initial_xyz = initial["vertices_world"]
    np.testing.assert_array_equal(target["initial_vertices_world"], initial_xyz)
    actual_xyz = after["vertices_world"]
    support = np.where(np.any(initial_xyz != clean, axis=1))[0]
    np.testing.assert_array_equal(support, target["support_ids"])
    active = np.where(np.any(initial["vertices_local"] != after["vertices_local"], axis=1))[0]
    np.testing.assert_array_equal(active, np.sort(ids))
    region, editable = initial["F_source_ids"], initial["I_ids"]
    normal = np.setdiff1d(editable, support)
    assert np.isin(active, editable).all()
    ell = read(prior / "SCORING_BINDING.json")["ell"]
    metrics = {}
    for name, group in (("support", support), ("region", region), ("normal_editable", normal)):
        before = np.linalg.norm(initial_xyz[group] - clean[group], axis=1)
        final = np.linalg.norm(actual_xyz[group] - clean[group], axis=1)
        rmse_before = float(np.sqrt(np.mean(before**2)))
        rmse_after = float(np.sqrt(np.mean(final**2)))
        metrics[name] = dict(count=len(group), before=rmse_before, after=rmse_after,
                             reduction=1-rmse_after/rmse_before if rmse_before else None,
                             after_over_ell=rmse_after/ell, p95=float(np.quantile(final, .95)), maximum=float(max(final)))
    assert metrics["support"]["reduction"] >= .30 and metrics["region"]["reduction"] > 0
    assert metrics["normal_editable"]["after_over_ell"] <= .014506080599458708
    counts = [len(np.intersect1d(active, support)), len(np.setdiff1d(active, support)), len(np.setdiff1d(support, active))]
    noop = next(x for x in read(prior / "CALIBRATION_v2_raw_proposal.json")["candidates"] if x["alpha"] == 0)
    noop_render = read(prior / noop["render_receipt"]["path"])
    images = {}
    for view in noop_render["views"]:
        name = view["specification"]["name"]
        reference = rgb(prior / "private/input/p0_images" / (name + ".png"))
        baseline = rgb(prior / view["image"]["path"])
        final = rgb(final_dir / "render00/images" / (name + ".png"))
        assert baseline.shape == reference.shape == final.shape == (640, 640, 3)
        images[name] = [int(np.abs(baseline-reference).sum()), int(np.abs(final-reference).sum())]

    # Run the evaluation function shipped in the reviewed commit with the exact
    # empty-weight payload convention used by its solver. No model is written.
    sys.path.insert(0, str(batch))
    from evaluate_response import sparse_field
    zero_id = np.array([editable.min()], dtype=ids.dtype)
    zeros = dict(source_ids=initial["source_ids"], weights=np.zeros(len(initial_xyz)))
    noop_payload = dict(source_ids=zero_id, displacements_world=np.zeros((1, 3)))
    try:
        sparse_field(initial, zeros, noop_payload, {"displacement_vector_world": [0., 0., 0.]})
    except ValueError as error:
        rejection = str(error)
    else:
        rejection = None
    assert rejection == "submitted_ids_outside_positive_weight_set"
    return dict(commit=COMMIT, public_files=len(public), manifest_sha256=digest(manifest),
                manifest_members=len(rows), manifest_bytes=sum(r["bytes"] for r in rows),
                TP_FP_FN=counts, metrics=metrics, image_absolute_sums_noop_then_final=images,
                zero_signal_evaluator_probe=dict(submitted_id=int(zero_id[0]), outcome=rejection))


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]).resolve()), indent=2, allow_nan=False))
