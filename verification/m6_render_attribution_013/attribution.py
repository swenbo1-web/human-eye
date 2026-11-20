"""Cross the saved 012 damaged and originally normal vertex states on private copies."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from engine import _run, artifact, read_blend, render
from evaluate import evaluate_packets
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np

CYCLE = "M6-RENDER-ATTRIBUTION-013"
BASELINE = "84ee794020a756f142db2927918be50d28abaeda"
PRIOR = HERE.parent / "m6_local_repair_pair_012"
PRIVATE = HERE / "private"
LABELS = ("AA", "AB", "BA", "BB")
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
GEOMETRY = ("source_ids", "matrix_world", "faces", "poly_offsets", "poly_vertices", "triangle_polygon_ids")
SCENE = ("other_objects_sha256", "target_materials_sha256", "scene_structure_sha256", "target_topology_sha256")


def require(ref):
    path = (HERE / ref["path"]).resolve()
    if not path.is_relative_to(HERE) and not path.is_relative_to(PRIOR):
        raise ValueError("artifact_outside_fixed_research_scope")
    actual = identity(path)
    if any(actual[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("artifact_identity_changed_" + path.name)
    return path


def fresh(path, value):
    target = HERE / path
    if target.exists():
        raise FileExistsError("retain_existing_artifact_" + str(target))
    write(target, value)


def packet(ref):
    with np.load(require(ref), allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def exact(left, right):
    return left.shape == right.shape and left.dtype == right.dtype and left.tobytes() == right.tobytes()


def native_diff(before, after):
    if before.dtype != np.float32 or after.dtype != np.float32 or before.shape != after.shape:
        raise ValueError("different_native_geometry_or_dtype")
    return np.any(before.view(np.uint32) != after.view(np.uint32), axis=1)


def scene_checks(reference, candidate):
    a, b = read(require(reference)), read(require(candidate))
    return dict(full_scene_record_exact=a == b, **{key: a[key] == b[key] for key in SCENE})


def load_prior(history):
    return {key: packet(row["readback"]) for key, row in history["cases"].items()}


def make_domains(historical):
    original = load_prior(historical)
    reference, initial = original["normal"], original["initial"]
    editable = packet(historical["public_packet"])["I_ids"]
    n = len(initial["source_ids"])
    if not np.array_equal(initial["source_ids"], np.arange(n)) or len(editable) != 148 or len(np.unique(editable)) != 148:
        raise ValueError("fixed_012_source_ID_or_editable_domain_changed")
    if not all(exact(initial[name], row[name]) for row in original.values() for name in GEOMETRY):
        raise ValueError("one_prior_mesh_topology_or_transform_changed")
    support = np.flatnonzero(native_diff(reference["vertices_local"], initial["vertices_local"]))
    normal = np.setdiff1d(editable, support)
    outside = np.setdiff1d(initial["source_ids"], editable)
    if len(support) != 66 or len(normal) != 82 or not np.isin(support, editable).all():
        raise ValueError("actual_saved_S_or_U_membership_changed")
    for label in LABELS[::3]:
        native = original[label]["vertices_local"]
        if native_diff(initial["vertices_local"], native)[outside].any():
            raise ValueError("prior_endpoints_changed_outside_I")
        scenes = scene_checks(historical["cases"]["initial"]["scene"], historical["cases"][label]["scene"])
        if not all(scenes.values()):
            raise ValueError("prior_endpoint_scene_fingerprints_changed")
    if not all(scene_checks(historical["cases"]["initial"]["scene"], historical["cases"]["normal"]["scene"]).values()):
        raise ValueError("prior_normal_scene_fingerprints_changed")
    prior_assess = read(require(historical["assessment"]))
    if (prior_assess["actual_damaged_source_ids"] != support.tolist()
            or prior_assess["normal_editable_source_ids"] != normal.tolist()
            or prior_assess["pair_denominator"] != 1):
        raise ValueError("recomputed_native_partition_disagrees_with_audited_012")
    return original, dict(S=support, U=normal, outside_I=outside, I=editable)


def base_plan():
    result = read("PLAN.json")
    if result["baseline"] != BASELINE or result["cycle_id"] != CYCLE:
        raise ValueError("fixed_attribution_plan_mismatch")
    for ref in (*result["code"], result["contract"], result["worker_sources"], result["prior_history"]):
        require(ref)
    history = read(require(result["prior_history"]))
    return result, history


def bind():
    from history import check_prior

    started, cpu = time.perf_counter(), time.process_time()
    history = check_prior()
    _, domains = make_domains(history)
    worker_sources = read("WORKER_SOURCES.json")
    for row in worker_sources["inherited"]:
        now = identity(HERE / row["path"])
        if any(now[key] != row[key] for key in ("bytes", "sha256")):
            raise ValueError("fixed_reused_worker_identity_changed_" + row["path"])
    scopes = {domain: ids.tolist() for domain, ids in domains.items()}
    fresh("HISTORY_BEFORE.json", history)
    fresh("PLAN.json", dict(cycle_id=CYCLE, baseline=BASELINE, status="bound",
        UTC=datetime.now(timezone.utc).isoformat(), epoch=time.time(),
        contract=artifact(HERE / "CONTRACT.md"), worker_sources=artifact(HERE / "WORKER_SOURCES.json"),
        prior_history=artifact(HERE / "HISTORY_BEFORE.json"),
        code=[artifact(p) for p in sorted(HERE.glob("*.py"))],
        scope="Retrospective private evaluation. Exactly two native-coordinate splices of existing saved endpoints, no alternative inputs.",
        fields=dict(S="66 actually damaged vertices from native normal-to-initial bit difference",
                    U="82 originally normal editable vertices", outside_I="unchanged damaged initial coordinates"),
        domains=scopes, full_source_points=sum(len(scopes[k]) for k in ("S", "U", "outside_I")),
        configurations={"AA": ["A", "A"], "AB": ["A", "B"], "BA": ["B", "A"], "BB": ["B", "B"]},
        configuration_label_order=["S donor", "U donor"], render_configuration_order=list(LABELS),
        fixed_views=history["views"],
        endpoint_control="Use original immutable AA and BB Blend, same render code and cameras as hybrids. Compare full decoded RGB with 012 for each view.",
        technical_policy="Exact native/ID/domain and shared scene checks. Common 012 topology, deformation and contact QA from same damaged save. Report seam distributions without a new threshold.",
        sign_convention="At fixed S report U_B-U_A. Interaction is the fixed-S_B U contrast minus the fixed-S_A U contrast. At fixed U report S_B-S_A.",
        budgets=dict(hybrids=2, hybrid_frames=4, endpoint_frames=4, new_model_sessions=0, training=0,
                     paid_API=0, new_assets=0, optimizer=0, product_deployment=0),
        binding_wall_s=time.perf_counter() - started, binding_CPU_s=time.process_time() - cpu))
    print(dict(status="bound", S=len(scopes["S"]), U=len(scopes["U"]), outside=len(scopes["outside_I"])))


def compose_native(initial, endpoint_a, endpoint_b, label, domains):
    sources = {"A": endpoint_a["vertices_local"], "B": endpoint_b["vertices_local"]}
    expected = initial["vertices_local"].copy()
    for donor, domain in zip(label, ("S", "U"), strict=True):
        ids = domains[domain]
        expected[ids] = sources[donor][ids]
    return expected


def save_mix(base, expected_native, initial, label):
    folder = PRIVATE / "configurations" / label
    folder.mkdir(parents=True, exist_ok=False)
    expected_file = folder / "native_expected.npz"
    with expected_file.open("xb") as stream:
        np.savez_compressed(stream, vertices_local=expected_native, source_ids=initial["source_ids"])
    previous = artifact(require(base["blend"]))
    expected_ref = artifact(expected_file)
    output = folder / "model.blend"
    job = dict(current_blend=previous["path"], expected_input_sha256=previous["sha256"], object_name="surface",
               expected_native_npz=str(expected_file), output_blend=str(output))
    receipt, evidence = _run("blender_mix.py", job, label + "_compose")
    saved = artifact(output)
    if (receipt["operation"] != "native_coordinate_splice" or receipt["status"] != "saved"
            or receipt["input_blend"] != previous or receipt["expected_native_npz"] != expected_ref
            or receipt["output_blend"] != saved or receipt["independent_readback_required"] is not True
            or artifact(Path(previous["path"])) != previous or artifact(expected_file) != expected_ref):
        raise ValueError("mixer_receipt_or_source_identity_mismatch_" + label)
    reopened = read_blend(output, folder / "reopened", label + "_reopen")
    return dict(reopened, mix_write=evidence, expected_native=expected_ref)


def compose():
    started, cpu = time.perf_counter(), time.process_time()
    plan, history = base_plan()
    original, domains = make_domains(history)
    if plan["domains"] != {key: ids.tolist() for key, ids in domains.items()}:
        raise ValueError("prebound_domain_membership_changed")
    initial, A, B = (original[key] for key in ("initial", "AA", "BB"))
    configurations = {}
    for label in LABELS:
        expected = compose_native(initial, A, B, label, domains)
        record = history["cases"][label] if label in ("AA", "BB") else save_mix(history["cases"]["initial"], expected, initial, label)
        actual = packet(record["readback"])
        native = actual["vertices_local"]
        changed = native_diff(initial["vertices_local"], native)
        bitwise = {domain: exact(expected[domains[domain]], native[domains[domain]])
                   for domain in ("S", "U", "outside_I")}
        topology = {key: exact(actual[key], initial[key]) for key in GEOMETRY}
        scenes = scene_checks(history["cases"]["initial"]["scene"], record["scene"])
        verified = all(bitwise.values()) and all(topology.values()) and all(scenes.values())
        configurations[label] = dict(record, donor_S=label[0], donor_U=label[1],
            actual_changed_points=int(changed.sum()), actual_changed_by_domain={
                key: int(changed[domains[key]].sum()) for key in ("S", "U", "outside_I")},
            matching_native_uint32=bitwise, matching_structure=topology, matching_scene=scenes,
            independent_saved_geometry_verified=verified)
    fresh("CONFIGURATIONS.json", dict(cycle_id=CYCLE, plan=artifact(HERE / "PLAN.json"),
        configurations=configurations, status="ready" if all(c["independent_saved_geometry_verified"]
            for c in configurations.values()) else "coordinate_or_structure_mismatch",
        elapsed_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu))
    print(dict(status=read("CONFIGURATIONS.json")["status"],
               actual_changed={key: row["actual_changed_by_domain"] for key, row in configurations.items()}))


def normalize_views(render_result, images_dir):
    images_dir.mkdir(parents=True, exist_ok=False)
    bound = []
    for view in render_result["views"]:
        raw = require(view["image"]).read_bytes()
        cleaned = neutral_png(raw)
        pixels, decoded = read_png_rgb(raw), read_png_rgb(cleaned)
        if not exact(pixels, decoded) or pixels.shape != (640, 640, 3):
            raise ValueError("original_012_RGB_denominator_or_pixel_identity_changed")
        name = view["specification"]["name"]
        path = images_dir / (name + ".png")
        path.write_bytes(cleaned)
        bound.append(dict(role=name, image=artifact(path), rgb_SHA256=hashlib.sha256(pixels.tobytes()).hexdigest(),
                          samples=int(pixels.size), camera={key: view[key] for key in CAMERA_KEYS}))
    return bound


def render_all():
    started, cpu = time.perf_counter(), time.process_time()
    plan, history = base_plan()
    configuration_record = read("CONFIGURATIONS.json")
    if configuration_record["status"] != "ready":
        raise ValueError("no_render_on_unverified_mixed_coordinates")
    if require(configuration_record["plan"]) != HERE / "PLAN.json":
        raise ValueError("configured_plan_binding_changed")
    configurations = configuration_record["configurations"]
    output = {}
    traces = {}
    for label in LABELS:
        folder = PRIVATE / "renders" / label
        rendering = render(require(configurations[label]["blend"]), plan["fixed_views"], folder / "raw",
                           label + "_views")
        rows = normalize_views(rendering, folder / "neutral")
        if ([row["camera"] for row in rows] != [row["camera"] for row in history["references"]]
                or [row["role"] for row in rows] != [row["role"] for row in history["references"]]):
            raise ValueError("fixed_historical_camera_projection_changed_" + label)
        output[label] = rows
        traces[label] = rendering
    fresh("RENDERS.json", dict(cycle_id=CYCLE, status="eight_actual_frames",
        plan=artifact(HERE / "PLAN.json"), configurations=artifact(HERE / "CONFIGURATIONS.json"),
        render_traces=traces, images=output, actual_hybrid_frames=4, actual_control_frames=4,
        elapsed_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu))
    print(dict(status="rendered", actual_frames=sum(len(rows) for rows in output.values())))


def magnitude(points, ids, ell):
    lengths = np.linalg.norm(points[ids], axis=1)
    return dict(points=len(ids), RMS=float(np.sqrt(np.mean(lengths**2))),
                RMS_over_ell=float(np.sqrt(np.mean(lengths**2))) / ell)


def quality(geometry, initial, record, history, folder, domains):
    start = time.perf_counter()
    spec = require(history["spec"])
    qa = evaluate_packets(require(history["public_packet"]), require(record["readback"]),
        require(history["public_packet"]), spec,
        before_state_path=require(history["cases"]["initial"]["scene"]), after_state_path=require(record["scene"]))
    fresh(folder, qa)
    world = geometry["vertices_world"] - initial["vertices_world"]
    ell = read(spec)["ell"]
    return dict(status=qa["status"], checks=qa["checks"], qa=artifact(folder),
        technical_pass=qa["status"] == "pass" and record["independent_saved_geometry_verified"],
        I_motion=magnitude(world, domains["I"], ell), U_motion=magnitude(world, domains["U"], ell),
        S_motion=magnitude(world, domains["S"], ell),
        actual_reversal_count=len(qa["raw_geometry"]["actual_faces"]["stable_key_reversed"]),
        actual_new_degenerate_count=len(qa["raw_geometry"]["actual_faces"]["definite_new_degenerate"]),
        contact=qa["geometry"]["self_intersection"],
        full_scene=record["matching_scene"], outside_I_exact=record["matching_native_uint32"]["outside_I"],
        elapsed_s=time.perf_counter()-start)


def reliability(quality_by_case, endpoint_ok):
    groups = {"fixed_S_A": ("AA", "AB"), "fixed_S_B": ("BA", "BB"),
              "fixed_U_A": ("AA", "BA"), "fixed_U_B": ("AB", "BB"),
              "interaction": LABELS}
    return {name: dict(interpretable=endpoint_ok and all(quality_by_case[label]["technical_pass"] for label in labels),
                       cases=list(labels), endpoints_reproduced=endpoint_ok,
                       technically_invalid=[label for label in labels if not quality_by_case[label]["technical_pass"]])
            for name, labels in groups.items()}


def score_all():
    from attribution_math import score, seam_metrics

    started, cpu = time.perf_counter(), time.process_time()
    plan, history = base_plan()
    record = read("RENDERS.json")
    config_record = read(require(record["configurations"]))
    configurations = config_record["configurations"]
    original, domains = make_domains(history)
    initial = original["initial"]
    arrays = {label: packet(value["readback"]) for label, value in configurations.items()}
    tech_folder = PRIVATE / "quality"
    # QA leaves one full report per configuration, supporting independent inspection.
    tech_folder.mkdir(parents=True, exist_ok=True)
    assessment = {label: quality(arrays[label], initial, configurations[label], history,
                                 tech_folder / (label + ".json"), domains) for label in LABELS}
    contrasts = score(record["images"], history["references"], history["endpoint_images"])
    seam = seam_metrics(initial, arrays["AA"], arrays["BB"], arrays["AB"], arrays["BA"], domains["S"], domains["U"])
    controls = contrasts["endpoint_reproduction"]["pass"]
    scope = reliability(assessment, controls)
    labels = ("fixed_S_A", "fixed_S_B", "fixed_U_A", "fixed_U_B", "interaction")
    robust = all(scope[key]["interpretable"] for key in labels)
    totals = dict(cycle_id=CYCLE, status="measured" if robust else "measured_with_uninterpretable_conditions",
        plan=artifact(HERE / "PLAN.json"), renders=artifact(HERE / "RENDERS.json"),
        configurations=artifact(HERE / "CONFIGURATIONS.json"), scoring=contrasts,
        technical=assessment, seam=seam, interpretation_gates=scope,
        limits="Post hoc cross-over on one fixed mesh, target and views. Pixel contrast is a whole-render comparison; it cannot locate individual vertices. No total-RMS rematching, interpolation or seam smoothing.",
        elapsed_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu,
        counters=dict(new_model_sessions=0, training=0, paid_API=0, new_assets=0, optimized_candidates=0, product_deployment=0))
    fresh("RESULTS.json", totals)
    print(json.dumps(dict(status=totals["status"], combined=contrasts["combined"],
                          endpoint_reproduction=controls, technical={label: row["status"] for label, row in assessment.items()})))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("bind", "compose", "render", "score"))
    args = parser.parse_args()
    {"bind": bind, "compose": compose, "render": render_all, "score": score_all}[args.phase]()


if __name__ == "__main__":
    main()
