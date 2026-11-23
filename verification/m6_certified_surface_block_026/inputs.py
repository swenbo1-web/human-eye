"""Freeze 026's existing P1 native rows, two controls and all 64 rigid queries.

Input binding only: no Blender, candidate distance predicate or performance
selection.  World vertices are taken directly from the existing actual export.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private/inputs"
DEFAULT = PRIVATE / "INPUTS.json"
CONTRACT = "1301df232c5f41113a47e14acc42e6ae3028ee62"
CONTRACT_PATH = "docs/M6_CERTIFIED_SURFACE_BLOCK_026_TASK.md"
ARCHIVE_GIT = "75f75b920c9e21a0148cfca110ae04e75b8641d6"
RUN = Path("D:/he_m4_yanyite_opposite_direction_product_native_001")
ROLE = "0135bbc4-c6c7-4003-a402-6f2e0283497d"
PINS = {
    "source": (RUN / "slots/P1/initial_capture/TERMINAL_SOURCE.json", "d4363d9a84c9338b7140b9ec950f2d8d6b9d27b9880fdec0d97ce1275bde0387"),
    "blend": (RUN / "slots/P1/native/input.blend", "614684bb54bcbea6f2494fe704a0f77dd2a607fdba115a391686abdb362b8a7d"),
    "reference": (RUN / "preflight/OPPOSITE_TRUTH.json", "e8cb1a109c177b434bb65cb4784053504f64868b3145e32030bde5359f25083e"),
    "reference_source": (Path("D:/he_m1_yanyite_foot_region_image_evidence_consumption_001/slots/B1/TERMINAL_SOURCE.json"), "f52fc746cea933725ffe5a0c7602b2893914c331b427b83366259b283de1f5fb"),
}
CONTROLS = {
    "negative_y": {"box": ((-.08, -.112, 0), (.08, -.09, .05)), "faces": 301, "vertices": 225,
        "rows_sha256": "c5094b937cdc4e22d516efe7cfca999b6ed36fa22956038b693e2d848b60310d"},
    "positive_y": {"box": ((-.08, .085, 0), (.08, .105, .05)), "faces": 136, "vertices": 107,
        "rows_sha256": "c35941e6477bef1347e6e034b0526f792bba981cdc364da2a1b3d969a934eab5"},
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def verify(ref):
    now = artifact(ref["path"])
    if any(now[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("frozen_input_changed:" + ref["path"])


def _pin(name):
    path, expected = PINS[name]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("original_source_pin_changed:" + name)
    return raw


def _fresh(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("refuse_to_replace_frozen_input:" + str(path))
        return
    with path.open("xb") as stream:
        stream.write(raw)


def _array_ref(value):
    return {"dtype": value.dtype.str, "shape": list(value.shape), "bytes": value.nbytes,
            "sha256": hashlib.sha256(value.tobytes(order="C")).hexdigest(), "order": "C"}


def _arrays(source):
    if (source["source"]["frame"], source["source"]["subframe"], source["source"]["scale_length"],
            source["source"]["asset_sha256"]) != (1, 0.0, 1.0, PINS["blend"][1]):
        raise ValueError("fixed_frame_world_metre_asset_context_changed")
    objects = {o["name"]: o for o in source["objects"]}
    if set(objects) != {ROLE, "Cube"}:
        raise ValueError("full_two_object_source_required")
    role, cube = objects[ROLE], objects["Cube"]
    values = {}
    for prefix, obj in (("source", role), ("cube", cube)):
        mesh = obj["evaluated"]
        # No second matrix application: these are the captured world metres.
        vertices = np.ascontiguousarray(mesh["vertices_world_m"], dtype="<f8")
        faces = np.ascontiguousarray(mesh["triangles"], dtype="<i8")
        polygons = np.ascontiguousarray(mesh["triangle_polygons"], dtype="<i8")
        expected = ((27304, 3), (53264, 3)) if prefix == "source" else ((8, 3), (12, 3))
        if vertices.shape != expected[0] or faces.shape != expected[1] or polygons.shape != (len(faces),):
            raise ValueError("complete_native_counts_or_polygon_mapping_changed:" + prefix)
        if not np.isfinite(vertices).all() or faces.min() < 0 or faces.max() >= len(vertices):
            raise ValueError("invalid_actual_source_arrays:" + prefix)
        values[prefix + "_vertices_f64"] = vertices
        values[prefix + "_faces_i64"] = faces
        values[prefix + "_triangle_polygons_i64"] = polygons
    values["source_rows_i64"] = np.arange(53264, dtype="<i8")
    for name, spec in CONTROLS.items():
        low, high = np.asarray(spec["box"][0]), np.asarray(spec["box"][1])
        inside = ((values["source_vertices_f64"] >= low) & (values["source_vertices_f64"] <= high)).all(axis=1)
        rows = np.ascontiguousarray(np.flatnonzero(inside[values["source_faces_i64"]].all(axis=1)), dtype="<i8")
        vertices = np.unique(values["source_faces_i64"][rows])
        row_sha = hashlib.sha256(json.dumps(rows.tolist(), separators=(",", ":")).encode()).hexdigest()
        if len(rows) != spec["faces"] or len(vertices) != spec["vertices"] or row_sha != spec["rows_sha256"]:
            raise ValueError("unchanged_native_control_selection_failed:" + name)
        values["control_" + name + "_rows_i64"] = rows
    if np.intersect1d(values["control_negative_y_rows_i64"], values["control_positive_y_rows_i64"]).size:
        raise ValueError("historical_controls_no_longer_disjoint")
    return values


def _reference_binding(source, reference_source, reference, arrays):
    # The old independent result used a different actual capture.  Inherit it
    # only after exact complete world/ordered-row identity for both objects.
    first = {o["name"]: o for o in source["objects"]}
    second = {o["name"]: o for o in reference_source["objects"]}
    if set(first) != set(second) or not reference["passed"] or reference["asset_sha256"] != PINS["blend"][1]:
        raise ValueError("historical_reference_source_scope_failed")
    for name in first:
        for field in ("vertices_world_m", "triangles", "triangle_polygons"):
            if canonical(first[name]["evaluated"][field]) != canonical(second[name]["evaluated"][field]):
                raise ValueError("historical_reference_actual_geometry_differs:" + name + ":" + field)
    rows = []
    for name, spec in CONTROLS.items():
        old = reference["regions"][name]
        selected = arrays["control_" + name + "_rows_i64"].tolist()
        if old["triangle_ids"] != selected or old["ordered_triangle_ids_sha256"] != spec["rows_sha256"]:
            raise ValueError("historical_reference_native_rows_differs:" + name)
        rows.append({"id": name, "source_rows_array": "control_" + name + "_rows_i64",
                     "world_closed_box_m": spec["box"], "source_triangle_count": len(selected),
                     "source_vertex_count": spec["vertices"], "ordered_rows_json_sha256": spec["rows_sha256"],
                     "translation_numerators": [0, 0, 0], "translation_denominator": 1,
                     "threshold_numerator": 223, "threshold_denominator": 250,
                     "historical_independent_reference": {key: old[key] for key in (
                         "distance_exact", "distance_m", "at_least_0_892_m", "direction_world",
                         "source_point_world_m", "reference_point_world_m", "source_witness_triangle_ids",
                         "cube_witness_triangle_ids")}})
    return rows


def _queries():
    queries = []
    for r in range(8):
        for i in range(8):
            j = (3*i+r) % 8
            queries.append({"index": len(queries), "id": "main_%02d" % len(queries), "r": r, "i": i, "j": j,
                "translation_numerators": [13+i, 2*(4+j), 0], "translation_denominator": 128,
                "threshold_numerator": 1, "threshold_denominator": 512,
                "left_source": "source", "right_source": "source", "same_base_geometry": True})
    if len({(q["i"], q["j"]) for q in queries}) != 64:
        raise AssertionError("full_64_position_domain_not_frozen")
    return queries


def freeze(output_dir=None):
    began, cpu = time.perf_counter(), time.process_time()
    out = Path(output_dir).resolve() if output_dir else PRIVATE
    if not out.is_relative_to((HERE / "private").resolve()):
        raise ValueError("outputs_must_stay_in_026_private")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "INPUTS.json").exists():
        return load(out / "INPUTS.json")
    raws = {name: _pin(name) for name in PINS}
    source, reference_source, reference = (json.loads(raws[k]) for k in ("source", "reference_source", "reference"))
    arrays = _arrays(source)
    controls = _reference_binding(source, reference_source, reference, arrays)
    _fresh(out / "P1_TERMINAL_SOURCE.json", raws["source"])
    _fresh(out / "HISTORICAL_OPPOSITE_TRUTH.json", raws["reference"])
    contract = subprocess.check_output(["git", "show", CONTRACT + ":" + CONTRACT_PATH], cwd=ROOT)
    _fresh(out / "CONTRACT.md", contract)
    npz = out / "TWO_SOURCES.npz"
    if npz.exists():
        with np.load(npz, allow_pickle=False) as old:
            if set(old.files) != set(arrays) or any(_array_ref(old[k]) != _array_ref(v) for k, v in arrays.items()):
                raise ValueError("partial_frozen_npz_differs")
    else:
        with npz.open("xb") as stream:
            np.savez_compressed(stream, **arrays)
    queries = _queries()
    _fresh(out / "QUERIES.json", json.dumps(queries, ensure_ascii=False, indent=2).encode() + b"\n")
    role, cube = source["objects"]
    if role["name"] != ROLE or cube["name"] != "Cube":
        raise ValueError("original_native_object_order_changed")
    doc = {"schema": "m6-certified-surface-block-inputs-v1", "cycle_id": "M6-CERTIFIED-SURFACE-BLOCK-026",
        "contract_git": CONTRACT, "source_archive_git": ARCHIVE_GIT,
        "files": {"inputs_source": artifact(__file__), "source_json": artifact(out / "P1_TERMINAL_SOURCE.json"),
            "two_sources_npz": artifact(npz), "queries": artifact(out / "QUERIES.json"),
            "contract": artifact(out / "CONTRACT.md"), "historical_reference": artifact(out / "HISTORICAL_OPPOSITE_TRUTH.json")},
        "upstream": {name: artifact(path) for name, (path, _) in PINS.items()},
        "arrays": {name: _array_ref(v) for name, v in arrays.items()},
        "array_aliases": {"control_a_rows_i64": "control_negative_y_rows_i64", "control_b_rows_i64": "control_positive_y_rows_i64"},
        "objects": [{"name": o["name"], "object_id": o["object_id"], "mesh_name": o["mesh_name"],
            "matrix_world": o["matrix_world"], "native_matrix_world": o["native_matrix_world"],
            "vertices": len(o["evaluated"]["vertices_world_m"]), "triangles": len(o["evaluated"]["triangles"]),
            "polygon_count": o["evaluated"]["polygon_count"], "parent": o["parent"], "modifiers": o["modifiers"],
            "visible_get": o["visible_get"], "display": o["display"]} for o in (role, cube)],
        "coordinate_frame": "world", "unit": "m", "frame": 1, "source_metadata": source["source"],
        "source_vertex_policy": "exact archived evaluated.vertices_world_m binary64; no matrix reapplied; no recentering or rescaling",
        "source_row_policy": "all 53264 original evaluated.triangles rows, order and orientation preserved, including any degenerate or duplicate rows",
        "geometry_generation_key": "P1:" + PINS["source"][1] + ":evaluated:ordered_world_binary64",
        "base_geometry_sha256": hashlib.sha256(arrays["source_vertices_f64"].tobytes()+arrays["source_faces_i64"].tobytes()).hexdigest(),
        "queries": queries, "query_order": [q["id"] for q in queries], "independent_check_indices": [0,7,15,31,47,63],
        "controls": controls, "historical_reference_binding": "complete two-object world vertices/ordered triangles/triangle_polygon_ids exactly equal archived independent-reference capture before adopting its values",
        "decoded_array_bytes": sum(v.nbytes for v in arrays.values()),
        "cold_input_options": {"npz": "read/decompress/verify frozen NPZ; original JSON-to-NPZ setup charged separately",
                               "json": "read/decode frozen actual P1 JSON and create the same arrays; no geometry solver"},
        "work": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu,
                 "scope": "source hash reads/JSON decoding/identity checks/selection/NPZ encoding/copies/64 query manifest; excludes result publication"},
        "Blender": 0, "models": 0, "candidate_solver_calls": 0, "gate": "inputs_frozen_before_solves"}
    _fresh(out / "INPUTS.json", json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n")
    return load(out / "INPUTS.json")


def load(path=None, *, verify_files=True):
    doc = json.loads(Path(path or DEFAULT).read_bytes())
    if verify_files:
        for ref in [*doc["files"].values(), *doc["upstream"].values()]:
            verify(ref)
    if doc["queries"] != _queries():
        raise ValueError("frozen_query_matrix_changed")
    return doc


def load_arrays(manifest=None, *, backend="npz", verify_arrays=True):
    doc = manifest if isinstance(manifest, dict) else load(manifest)
    if backend == "npz":
        with np.load(doc["files"]["two_sources_npz"]["path"], allow_pickle=False) as pack:
            arrays = {name: np.ascontiguousarray(pack[name]) for name in doc["arrays"]}
    elif backend == "json":
        arrays = _arrays(json.loads(Path(doc["files"]["source_json"]["path"]).read_bytes()))
    else:
        raise ValueError("input_backend_must_be_npz_or_json")
    for name, value in arrays.items():
        if verify_arrays and _array_ref(value) != doc["arrays"][name]:
            raise ValueError("frozen_decoded_array_changed:" + name)
        value.flags.writeable = False
    arrays.update({alias: arrays[name] for alias, name in doc["array_aliases"].items()})
    return arrays


def query_translation(query):
    return tuple(Fraction(n, query["translation_denominator"]) for n in query["translation_numerators"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    doc = load() if args.verify else freeze()
    print(json.dumps({"manifest": artifact(DEFAULT), "gate": doc["gate"], "main_queries": len(doc["queries"]),
                      "controls": [c["id"] for c in doc["controls"]], "work": doc["work"]}))
