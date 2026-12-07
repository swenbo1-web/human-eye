"""Freeze 092 area and registration denominators before any new draft is scored."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_subdivided_skin_visibility_090/scoring"))
from rays090 import assert_that, pin, read, save
from trial_score089 import artec_data

MASTER = "4aee0690dec6d4e556e60c3877f4a20f82ab1271"
BOOK = "verification/m6_restoration_reference_choice_092/CASEBOOK.json"
BOOK_SHA = "0cd13de7db47c9ef7a2fc60b5dac5fede14d42b4be04b3bca4b68ea21aa9ccee"
REVISION = "verification/m6_continuous_stroke_midpoint_091_review/RESULT.json"
REVISION_SHA = "4deb4f661a706d23d6c6cf1faf98b9e12afba8dd0fdf2d8050181bae9dabc98d"
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092"
PRIVATE = ROOT / "scoring"
LOCK = PRIVATE / "INDEPENDENT_DOMAIN.json"
PRIOR = RUNS / "M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091"
EXPERIMENT = "M6-PLUGIN-HELD-OUT-SKIN-TARGET-075"


def git_json(path, digest):
    data = subprocess.check_output(["git", "show", f"{MASTER}:{path}"], cwd=VERIFY.parent)
    assert_that(sha256(data).hexdigest() == digest, "Frozen source digest changed")
    return json.loads(data)


def exact(row):
    path = Path(row["path"]).resolve(strict=True)
    found = pin(path)
    assert_that(all(found[k] == row[k] for k in ("sha256", "bytes")), f"Changed source {path}")
    return path


def lee(book):
    inputs = book["lee_public_inputs"]
    for row in inputs.values():
        for original in (row["scene"], row["arrays"], row["public_packet"], row["registration"], *row["photos"].values()):
            exact(original)
    fixture = inputs["damaged"]
    geometry = exact(fixture["arrays"])
    registration = read(exact(fixture["registration"]))
    picture = registration["observation"]["cameras"]["front"]
    chart = registration["chart"]
    assert_that(registration["units_are_artificial"] and chart["repeat_u"] == .00035 and chart["span_world"] == .06,
                "Old calibration unavailable")
    with np.load(geometry, allow_pickle=False) as d:
        sites = d["valid"] & d["target"] & ~d["hard_protection"]
        rows = np.flatnonzero(sites)
        faces = np.unique(d["source_ids"][rows])
        center = np.flatnonzero(sites & (np.abs(d["uv"][:, 0]) < 1.e-9) &
                                (np.abs(d["uv"][:, 1]-.1875) < 1.e-9))
        assert_that(len(rows) == 285 and len(faces) == 68 and len(center) == 1 and
                    np.all(d["visibility_repeat_u"][rows] <= .00035), "Fixed 075 native coverage differed")
        id_hash = sha256(np.ascontiguousarray(faces.astype("<i8")).tobytes()).hexdigest()
        assert_that(id_hash == book["lee_mesh_evidence"]["target_triangle_ids_before_any_trial_sha256"],
                    "Native target face set changed")
        proof = {}
        for name, axis in (("line_h", 0), ("line_v", 1), ("line_p", 0)):
            indices = np.flatnonzero(d[name] & sites)
            proof[name] = {"indices": indices.tolist(), "axis_uv": axis,
                           "distinct_faces": int(np.unique(d["source_ids"][indices]).size),
                           "stations": int(indices.size)}
        assert_that([(e["stations"], e["distinct_faces"]) for e in proof.values()] ==
                    [(21, 13), (17, 10), (17, 10)], "Fixed 075 line coverage differed")
        point = int(center[0])
        anchor = {"station": point, "triangle": int(d["source_ids"][point]), "uv": d["uv"][point].tolist(),
                  "barycentric": d["barycentric"][point].tolist(),
                  "world": d["current_points"][point].tolist()}
        hard_count = int(np.count_nonzero(d["hard_protection"]))
    holder = RUNS / EXPERIMENT / "fixture/private_score/build_003/lee_perry_smith/SEAL.json"
    truth = read(holder)["raw_healthy"]
    exact(truth)
    shifts = [[0., 0.], [.00035, 0.], [-.00035, 0.], [0., .00035], [0., -.00035]]
    return {
        "source": fixture, "known_history": inputs["archived_shape"], "relit": inputs["other_light"],
        "private_truth_envelope_checked_but_not_loaded": {"seal": pin(holder), "truth": truth},
        "native_domain_face_ids": faces.tolist(), "native_domain_face_list_i8_sha256": id_hash,
        "valid_target_stations": rows.tolist(), "n_unsafe_chart_sites": hard_count,
        "axes": {"positive_u": "away from nose", "positive_v": "toward cheek",
                 "axial_world": [row[2] for row in picture["world_camera"][:3]]},
        "scene_units_per_U": .06, "scene_mm_per_U": 60., "repeat_U": .00035, "strict_gain_U": .00070,
        "center": anchor, "lines": proof, "nominal_registration_perturbations_U": shifts,
        "score_domain_rule": "Compare all 68 fixed published native faces; strict unmarked area leaves out the face containing the actual selected point, if any, on every arm. Parallel line_p is withheld from selection/fit. Separately report fixed site masks and source identities; no retrospective drops or duplicates.",
    }


def components(faces, mask, world):
    neighbors = {}
    for row in np.flatnonzero(mask):
        for vertex in faces[row]:
            neighbors.setdefault(int(vertex), []).append(int(row))
    pending = set(map(int, np.flatnonzero(mask)))
    groups = []
    while pending:
        ids = [pending.pop()]
        for row in ids:
            for vertex in faces[row]:
                for adjacent in neighbors[int(vertex)]:
                    if adjacent in pending:
                        pending.remove(adjacent)
                        ids.append(adjacent)
        groups.append(np.array(sorted(ids)))
    groups.sort(key=lambda ids: float(world[faces[ids], 2].mean()), reverse=True)
    assert_that([len(g) for g in groups] == [243, 281], "Artec fixed components differ from independently published coverage")
    return {name: group.tolist() for name, group in zip(("near", "far"), groups, strict=True)}


def artec():
    data = read(PRIOR / "scoring/ACTUAL_MODEL_NATIVE_091.json")
    source = exact(data["native_arrays"])
    selection = data["model_selected_actual_same_material"]["two_ordinary_native_endpoints"]
    assert_that(selection["current"]["address"]["triangle"] == 73242, "Wrong 091 source choice")
    for role in selection.values():
        exact(role["source"])
    with np.load(source, allow_pickle=False) as d:
        before, faces = d["zero_mm"], d["faces"]
    fixed, setup, _, _, canon, allowed, _, hard, mask = artec_data()
    assert_that(mask.sum() == 524 and np.array_equal(faces, canon), "Wrong fixed Artec mask/topology")
    groups = components(faces, mask, before)
    return {
        "original_trial": pin(PRIOR / "scoring/ACTUAL_MODEL_NATIVE_091.json"),
        "real_saved_prior": data["actual_saved_blender"], "native_arrays_prior": pin(source),
        "material_pair": selection, "frozen_face_ids": np.flatnonzero(mask).tolist(), "components": groups,
        "component_permissions": {"near": "unchanged actual turn scope", "far": "read-only scoring"},
        "authorized_vertex_count": int(np.count_nonzero(allowed)),
        "hard_vertex_counts": {key: int(np.count_nonzero(value)) for key, value in hard.items()},
        "axis": setup["direction"], "repeat_mm": fixed["metric"]["repeat_mm"], "fold_ceiling_deg": 8.,
        "prior_independent_review": {"planning_commit": MASTER, "file": REVISION, "sha256": REVISION_SHA},
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    book = git_json(BOOK, BOOK_SHA)
    git_json(REVISION, REVISION_SHA)
    result = {"scope": "Independent score oracle only. No payload or fit inputs.",
              "contract": MASTER, "casebook": BOOK_SHA, "lee": lee(book), "artec": artec()}
    if args.check:
        assert_that(read(LOCK) == result, "Previously frozen data differed")
        print(pin(LOCK))
    else:
        LOCK.parent.mkdir(parents=True, exist_ok=True)
        print(save(LOCK, result))


if __name__ == "__main__":
    main()
