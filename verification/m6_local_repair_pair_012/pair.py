"""Register and execute one fixed same-RMS local-repair contrast."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common import identity, read, write
from engine import build, edit, read_blend, render
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

CYCLE = "M6-LOCAL-REPAIR-PAIR-012"
BASELINE = "65c214404ac291d603e2da61cfcd8132c5dd54a8"
CONTRACT = "460002775e4bd5f17e63d1a22f4a3cceae663fb9"
PRIVATE = HERE / "private"
OBJS = PRIVATE / "acquisition/spot_triangulated.obj"
TRUTH = PRIVATE / "truth"
PUBLIC = PRIVATE / "public"
CANDIDATES = PRIVATE / "candidates"
ARCHIVE_SHA = "1d4082da4e940f6a4cfdf648fd77e1647ac613c618dbff933f1ba23fad254608"
OBJ_SHA = "0738b5e8608fed74e5e8c7aa8dd0af97b4b74f9f6cbf7aac84cd7e40b2e44a75"
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
STRUCTURE = ("source_ids", "matrix_world", "faces", "poly_offsets", "poly_vertices", "triangle_polygon_ids")
DOMAIN = ("F_source_ids", "I_ids", "protected_ids", "B0_ids", "B1_ids", "local_edges")
VIEW_NAMES = ("view_plus", "view_minus")
LAUNCH = PRIVATE / "activity"
PARAMS = {
    "anchor_y_bbox_fraction": 0.50,
    "anchor_z_bbox_fraction": 0.42,
    "minimum_anchor_outward_normal_X": 0.65,
    "outer_roi_radius_over_kernel_R": 1.90,
    "kernel_R_over_source_Z_extent": 0.15,
    "side_minimum_x_over_anchor_x": 0.40,
    "damage_radius_over_kernel_R": 0.80,
    "damage_peak_over_clean_ell": 0.45,
    "candidate_B_shift_positive_Z_over_kernel_R": 0.30,
    "candidate_world_RMS_over_current_ell": 0.085,
    "maximum_row_over_ell": 1.0,
    "orthographic_scale_over_roi_bbox_diagonal": 1.50,
    "camera_distance_over_source_bbox_diagonal": 2.0,
    "resolution": [640, 640],
}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def absolute(path):
    path = (HERE / path).resolve()
    return dict(identity(path), path=str(path))


def require(ref):
    path = (HERE / ref["path"]).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("case_input_outside_012")
    fresh = absolute(path)
    if any(fresh[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("frozen_identity_changed_" + path.name)
    return path


def once(path, value):
    path = HERE / path
    if path.exists():
        raise FileExistsError("keep_existing_evidence_" + str(path))
    write(path, value)


def save_packet(path, **arrays):
    with path.open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    return absolute(path)


def arrays(ref):
    with np.load(require(ref), allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


def register():
    source = absolute(OBJS)
    archive = absolute(PRIVATE / "acquisition/spot.zip")
    if source["sha256"] != OBJ_SHA or archive["sha256"] != ARCHIVE_SHA:
        raise ValueError("fixed_author_archive_identity_changed")
    plan = dict(cycle_id=CYCLE, status="registered", baseline=BASELINE, contract_git=CONTRACT,
        epoch=time.time(), UTC=stamp(), source=source, archive=archive,
        selection=absolute(HERE / "SOURCE_SELECTION.json"), source_audit=absolute(HERE / "SOURCE_AUDIT.json"),
        contract=absolute(HERE / "CONTRACT.md"), parameters=PARAMS,
        code=[absolute(path) for path in sorted(HERE.glob("*.py"))],
        inherited_workers=absolute(HERE / "WORKER_SOURCES.json"),
        roi_rule="One connected lateral +X torso patch. Pick nearest eligible source vertex to the fixed normalized Y/Z trunk point, tie lowest ID; restrict side X and tangent radius; retain containing component; exclude induced-face boundary and its first neighbor ring from I.",
        direction="World +X is outward and displacement axis. Tangential coordinates are world Y and Z about the registered anchor. The +Z shift is fixed.",
        local_scale="Mean unique induced F edge length, measured on clean reopen for damage and damaged reopen for candidate budget, normalization and private gates.",
        damage_rule="One negative world-X application of compact (max(0,1-r^2))^2 scaled to fixed clean-ell peak, over registered I.",
        candidate_rule="Both use one identical compact (max(0,1-r^2))^2 world +X field. A at public anchor and B translated +Z. Normalize each whole-I RMS from public damaged geometry to a fixed multiple of damaged ell, including zeros. Peak above common budget means unformed; no shrink/retry.",
        reference="Use only two matched 45-degree oblique fit views, camera direction (+X +/- Z)/sqrt(2) and fixed orthographic render. Private mesh and mask blocked from candidate-stage Python opens. No image-based tuning.",
        related_design="Damage and candidates share the publicly fixed coordinate frame, anchor geometry and compact kernel family. The damage radius differs. A shares the public anchor with the dent, B is shifted; neither generator reads a private clean vertex array or actual damage mask.",
        comparison_budget=dict(assets=1, ROI=1, damaged_copies=1, nonzero_candidates=2, model_sessions=0,
            training=0, paid_API=0, deployment=0),
        support_reduction_min=0.30, normal_limit=0.014506080599458708, rms_gap_max=0.01,
        image_ranking="Compare sum of abs(uint8 RGB candidate minus reference) over both complete renders as an exact integer. Lower wins; tie unknown. Initial excluded from ranking.",
        image_scalar_samples_per_view=640 * 640 * 3, image_scalar_samples_total=2 * 640 * 640 * 3,
        comparability="Both actual candidates nonzero with distinct changed supports; RMS gap relative to larger <=1%. Both pass common technical and damage/ROI repair checks, exactly one normal-region violation.",
        phases="Register rules. Prep produces one isolated dent and private truth descriptor. Pair seals both proposals, actual readbacks, views and rank. Only independent assess then opens truth for scoring.")
    once("PLAN.json", plan)
    print(dict(status=plan["status"], identity=absolute(HERE / "PLAN.json")))


def verify_plan():
    plan = read("PLAN.json")
    if plan["cycle_id"] != CYCLE or plan["status"] != "registered" or plan["parameters"] != PARAMS:
        raise ValueError("fixed_plan_mismatch")
    for ref in [*plan["code"], plan["contract"], plan["inherited_workers"]]:
        require(ref)
    return plan


def parse_obj():
    vertices, faces = [], []
    for line in OBJS.read_text(encoding="ascii").splitlines():
        words = line.split()
        if not words:
            continue
        if words[0] == "v":
            if len(words) != 4:
                raise ValueError("unexpected_OBJ_vertex")
            vertices.append([float(item) for item in words[1:]])
        if words[0] == "f":
            if len(words) != 4:
                raise ValueError("expected_author_triangulation")
            faces.append([int(item.split("/", 1)[0]) - 1 for item in words[1:]])
    V, F = np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int64)
    if V.shape != (2930, 3) or not np.isfinite(V).all() or not len(F) or F.min() < 0 or F.max() >= len(V):
        raise ValueError("invalid_fixed_source_geometry")
    return V, F


def faces_edges(faces, *, counts=False):
    if not len(faces):
        raise ValueError("no_faces_in_fixed_region")
    pairs = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    return np.unique(np.sort(pairs, axis=1), axis=0, return_counts=counts)


def world(raw):
    return raw["vertices_world"]


def roi(vertices, faces):
    p = PARAMS
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    target_yz = lo[1:] + np.array([p["anchor_y_bbox_fraction"], p["anchor_z_bbox_fraction"]]) * (hi - lo)[1:]
    tri = vertices[faces]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal = np.zeros_like(vertices)
    for corner in range(3):
        np.add.at(normal, faces[:, corner], cross)
    lengths = np.linalg.norm(normal, axis=1)
    normal = np.divide(normal, lengths[:, None], out=np.zeros_like(normal), where=lengths[:, None] > 0)
    eligible = np.flatnonzero((vertices[:, 0] > (lo[0] + hi[0]) / 2) &
                              (normal[:, 0] >= p["minimum_anchor_outward_normal_X"]))
    if not len(eligible):
        raise ValueError("no_eligible_fixed_right_torso_anchor")
    ds = np.linalg.norm(vertices[eligible, 1:] - target_yz, axis=1)
    anchor = eligible[np.argmin(ds)]
    center = vertices[anchor]
    radius = p["kernel_R_over_source_Z_extent"] * (hi[2] - lo[2])
    tangent_distance = np.linalg.norm(vertices[:, 1:] - center[None, 1:], axis=1)
    side = (vertices[:, 0] >= center[0] * p["side_minimum_x_over_anchor_x"]) & (
        tangent_distance <= radius * p["outer_roi_radius_over_kernel_R"])
    edges = faces_edges(faces)
    inside = edges[side[edges].all(axis=1)]
    graph = csr_matrix((np.ones(len(inside)), (inside[:, 0], inside[:, 1])), shape=(len(vertices), len(vertices)))
    _, labels = connected_components(graph, directed=False)
    F = np.flatnonzero(labels == labels[anchor])
    local, counts = faces_edges(faces[np.isin(faces, F).all(axis=1)], counts=True)
    B0 = np.unique(local[counts == 1])
    B1 = np.setdiff1d(np.unique(local[np.isin(local, B0).any(axis=1)]), B0)
    I = np.setdiff1d(F, np.union1d(B0, B1))
    protected = np.setdiff1d(np.arange(len(vertices)), I)
    if anchor not in I or not len(B0) or not len(I):
        raise ValueError("anchor_not_in_legal_interior")
    midpoint = vertices[F].mean(axis=0)
    scale = p["orthographic_scale_over_roi_bbox_diagonal"] * float(np.linalg.norm(np.ptp(vertices[F], axis=0)))
    distance = p["camera_distance_over_source_bbox_diagonal"] * float(np.linalg.norm(hi - lo))
    views = [dict(name=name, location=(midpoint + distance * np.array([1, 0, sign]) / math.sqrt(2)).tolist(),
                  target=midpoint.tolist(), ortho_scale=scale, resolution=p["resolution"])
             for name, sign in zip(VIEW_NAMES, (1, -1), strict=True)]
    frame = dict(anchor_source_id=int(anchor), anchor_yz=center[1:].tolist(),
                 anchor_outward_normal=normal[anchor].tolist(), fixed_YZ_target=target_yz.tolist(),
                 kernel_R=float(radius), views=views, vertices=int(len(vertices)), F_points=int(len(F)),
                 I_points=int(len(I)), B0_points=int(len(B0)), B1_points=int(len(B1)))
    domains = dict(F_source_ids=F, I_ids=I, protected_ids=protected, B0_ids=B0, B1_ids=B1, local_edges=local)
    return frame, domains


def ell(vertices, edges):
    lengths = np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)
    scale = float(lengths.mean())
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("invalid_fixed_roi_edge_scale")
    return scale


def bump(vertices, ids, frame, radius, shift):
    offset = np.asarray(frame["anchor_yz"]) + np.array([0., shift])
    q = (vertices[ids, 1:] - offset) / radius
    return np.maximum(0., 1. - np.einsum("ij,ij->i", q, q)) ** 2


def sparse(path, ids, weights):
    active = weights != 0
    if not np.any(active):
        raise ValueError("planned_payload_is_zero")
    field = np.zeros((int(active.sum()), 3), dtype=np.float64)
    field[:, 0] = weights[active]
    return save_packet(path, source_ids=ids[active], displacements_world=field)


def delta(before, after):
    if any(not exact(before[k], after[k]) for k in STRUCTURE):
        raise ValueError("actual_geometry_topology_identity_changed")
    native = before["vertices_local"]
    final_native = after["vertices_local"]
    if native.dtype != np.float32 or final_native.dtype != np.float32 or native.shape != final_native.shape:
        raise ValueError("actual_reopen_native_dtype_or_shape_changed")
    changed = np.flatnonzero(np.any(native.view(np.uint32) != final_native.view(np.uint32), axis=1))
    return world(after) - world(before), changed


def exact(a, b):
    return a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes()


def rms(rows):
    return float(np.sqrt(np.mean(np.einsum("ij,ij->i", rows, rows))))


def render_public(blend, views, raw_directory, public_directory, label):
    render_result = render(blend, views, raw_directory, label)
    public_directory.mkdir(parents=True, exist_ok=False)
    images = []
    for row in render_result["views"]:
        raw = require(row["image"]).read_bytes()
        neutral = neutral_png(raw)
        raw_decoded, neutral_decoded = read_png_rgb(raw), read_png_rgb(neutral)
        samples = int(raw_decoded.size)
        if not exact(raw_decoded, neutral_decoded) or raw_decoded.shape != (640, 640, 3):
            raise ValueError("neutralization_or_fixed_rgb_denominator_changed")
        name = row["specification"]["name"]
        dest = public_directory / (name + ".png")
        dest.write_bytes(neutral)
        images.append(dict(role=name, image=absolute(dest), rgb_SHA256=hashlib.sha256(neutral_decoded.tobytes()).hexdigest(),
                           samples=samples, camera={k: row[k] for k in CAMERA_KEYS}))
    return dict(render=render_result, views=images)


def prepare():
    started, cpu = time.perf_counter(), time.process_time()
    plan = verify_plan()
    for key in ("source", "archive", "selection", "source_audit"):
        require(plan[key])
    TRUTH.mkdir(parents=True, exist_ok=False)
    PUBLIC.mkdir(parents=True, exist_ok=False)
    V, F = parse_obj()
    seed = save_packet(TRUTH / "source_seed.npz", vertices=V, faces=F)
    clean_saved = build(require(seed), OBJS, TRUTH / "saved", "normal_build")
    clean = read_blend(require(clean_saved["blend"]), TRUTH / "reopened", "normal_reopen")
    clean_arrays = arrays(clean["readback"])
    if not np.array_equal(clean_arrays["faces"], F) or not np.array_equal(clean_arrays["source_ids"], np.arange(len(V))):
        raise ValueError("source_mesh_topology_or_index_mapping_changed")
    if not exact(clean_arrays["vertices_local"], V.astype(np.float32)) or not exact(clean_arrays["matrix_world"], np.eye(4)):
        raise ValueError("source_coordinatization_changed")
    frame, domains = roi(world(clean_arrays), clean_arrays["faces"])
    I, edges = domains["I_ids"], domains["local_edges"]
    clean_ell = ell(world(clean_arrays), edges)
    frame.update(plan=absolute(HERE / "PLAN.json"), clean_ell=clean_ell, epoch=time.time())
    domain_ref = save_packet(TRUTH / "region_ids.npz", **domains)
    frame["domains"] = domain_ref
    once("FRAME_FREEZE.json", frame)
    reference = render_public(require(clean["blend"]), frame["views"], TRUTH / "reference_render",
                              PUBLIC / "references", "normal_reference_views")
    radius = frame["kernel_R"] * PARAMS["damage_radius_over_kernel_R"]
    weights = -clean_ell * PARAMS["damage_peak_over_clean_ell"] * bump(world(clean_arrays), I, frame, radius, 0.)
    if np.max(np.abs(weights)) > clean_ell * PARAMS["maximum_row_over_ell"]:
        raise ValueError("damage_would_exceed_preregistered_budget")
    damage_payload = sparse(TRUTH / "damage_delta.npz", I, weights)
    damage_saved = edit(require(clean["blend"]), require(damage_payload), require(domain_ref), PUBLIC / "damaged", "damage_once")
    damaged = read_blend(require(damage_saved["blend"]), PUBLIC / "damage_reopened", "damage_reopen")
    damaged_arrays = arrays(damaged["readback"])
    damage_world, support = delta(clean_arrays, damaged_arrays)
    if not len(support) or not np.isin(support, I).all():
        raise ValueError("damage_did_not_create_one_legal_nonzero_copy")
    packet = save_packet(PUBLIC / "input.npz", **damaged_arrays, **domains)
    damaged_ell = ell(world(damaged_arrays), edges)
    spec = dict(object_name="surface", unit="source_native_physical_length_unlabelled", ell=damaged_ell,
        max_operation_displacement_m=damaged_ell * PARAMS["maximum_row_over_ell"],
        max_cumulative_displacement_m=damaged_ell * PARAMS["maximum_row_over_ell"],
        world_preservation_tol=1e-6, geometry_gates={}, quality_gate={}, require_scene_preservation=True)
    once(PUBLIC / "spec.json", spec)
    baseline = render_public(require(damaged["blend"]), frame["views"], PUBLIC / "initial_render",
                             PUBLIC / "initial_images", "initial_views")
    private_descriptor = TRUTH / "NORMAL_TRUTH.json"
    once(private_descriptor, {key: clean[key] for key in ("readback", "blend", "scene", "receipt")})
    # Only this opaque descriptor is carried through the candidate stage. No true support is published.
    public_frame = {key: frame[key] for key in ("anchor_yz", "kernel_R", "views")}
    prepared = dict(cycle_id=CYCLE, status="prepared", epoch=time.time(), initial=damaged,
        packet=packet, spec=absolute(PUBLIC / "spec.json"), current_ell=damaged_ell, frame=public_frame,
        reference=reference["views"], baseline=baseline["views"], private_truth_descriptor=absolute(private_descriptor),
        plan=absolute(HERE / "PLAN.json"), frame_receipt=absolute(HERE / "FRAME_FREEZE.json"),
        wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)
    once("PREPARED.json", prepared)
    once(TRUTH / "PREPARATION.json", dict(clean_saved=clean_saved, clean_read=clean, clean_reference=reference,
        initial_write=damage_saved, initial_read=damaged, initial_render=baseline, damage_payload=damage_payload,
        damage_actual_native_points=int(len(support)), damage_actual_world_max=float(np.linalg.norm(damage_world, axis=1).max()),
        clean_ell=clean_ell, current_ell=damaged_ell,
        source_after=absolute(OBJS), archive_after=absolute(PRIVATE / "acquisition/spot.zip")))
    require(plan["source"])
    require(plan["archive"])
    print(dict(status="prepared", F_points=frame["F_points"], I_points=frame["I_points"], wall_s=prepared["wall_s"]))


def guard_private_reads():
    attempts = []
    denied = (TRUTH, PRIVATE / "acquisition")

    def check(event, arguments):
        if event != "open" or not isinstance(arguments[0], (str, bytes, Path)):
            return
        raw = arguments[0].decode() if isinstance(arguments[0], bytes) else arguments[0]
        path = Path(raw).resolve()
        if any(path.is_relative_to(location) for location in denied):
            attempts.append(path.as_posix())
            raise PermissionError("candidate_phase_has_no_private_geometry_access")

    sys.addaudithook(check)
    return attempts


def image_score(current, reference, samples_per_view):
    values = []
    for found, wanted in zip(current, reference, strict=True):
        if found["camera"] != wanted["camera"] or found["role"] != wanted["role"]:
            raise ValueError("camera_or_view_order_mismatch")
        X = read_png_rgb(require(found["image"]).read_bytes()).astype(np.int16)
        Y = read_png_rgb(require(wanted["image"]).read_bytes()).astype(np.int16)
        if X.shape != Y.shape or X.size != samples_per_view:
            raise ValueError("fixed_whole_image_shape_mismatch")
        error = int(np.abs(X - Y).sum(dtype=np.int64))
        values.append(dict(view=found["role"], absolute_sum=error, samples=int(X.size), MAE_DN=error / X.size,
                           candidate=found["image"], reference=wanted["image"]))
    return values


def seal():
    started, cpu = time.perf_counter(), time.process_time()
    blocked = guard_private_reads()
    plan = verify_plan()
    prepared = read("PREPARED.json")
    require(prepared["plan"])
    require(prepared["frame_receipt"])
    CANDIDATES.mkdir(parents=True, exist_ok=False)
    public = arrays(prepared["packet"])
    I = public["I_ids"]
    current_ell = ell(world(public), public["local_edges"])
    if current_ell != prepared["current_ell"]:
        raise ValueError("public_scale_binding_changed")
    frame = prepared["frame"]
    radius = frame["kernel_R"]
    payloads = {}
    for label, shift in (("A", 0.), ("B", radius * PARAMS["candidate_B_shift_positive_Z_over_kernel_R"])):
        folder = CANDIDATES / label
        folder.mkdir()
        g = bump(world(public), I, frame, radius, shift)
        base_rms = float(np.sqrt(np.mean(g ** 2)))
        if base_rms <= 0.:
            raise ValueError("planned_candidate_has_no_nonzero_region")
        weights = g * (PARAMS["candidate_world_RMS_over_current_ell"] * current_ell / base_rms)
        if np.max(np.abs(weights)) > current_ell * PARAMS["maximum_row_over_ell"]:
            raise ValueError("planned_candidate_exceeds_common_budget")
        proposed = sparse(folder / "delta.npz", I, weights)
        payloads[label] = dict(payload=proposed, shift_Z_source_unit=float(shift), active_rows=int(np.count_nonzero(weights)),
                               requested_world_RMS=float(np.sqrt(np.mean(weights ** 2))),
                               maximum_world=float(np.max(np.abs(weights))))
    once("PAYLOADS_FREEZE.json", dict(plan=prepared["plan"], epoch=time.time(), candidates=payloads, public_packet=prepared["packet"]))
    candidates = {}
    initial = require(prepared["initial"]["blend"])
    scores = {"initial": image_score(prepared["baseline"], prepared["reference"], plan["image_scalar_samples_per_view"])}
    for label, proposed in payloads.items():
        folder = CANDIDATES / label
        saved = edit(initial, require(proposed["payload"]), require(prepared["packet"]), folder / "saved", label + "_edit")
        reopened = read_blend(require(saved["blend"]), folder / "reopened", label + "_reopen")
        result = arrays(reopened["readback"])
        v, changed = delta(public, result)
        observed = render_public(require(reopened["blend"]), frame["views"], folder / "render",
                                 folder / "images", label + "_views")
        scores[label] = image_score(observed["views"], prepared["reference"], plan["image_scalar_samples_per_view"])
        candidates[label] = dict(reopened, payload=proposed["payload"], saved=saved, rendered=observed,
            actual_changed_ids=changed.tolist(), actual_changed_count=int(len(changed)),
            actual_all_I_world_RMS=rms(v[I]), actual_maximum_world=float(np.linalg.norm(v, axis=1).max()),
            outside_I_changed=int(np.sum(~np.isin(changed, I))))
    summed = {label: sum(row["absolute_sum"] for row in views) for label, views in scores.items()}
    magnitudes = [row["actual_all_I_world_RMS"] for row in candidates.values()]
    gap = abs(magnitudes[0] - magnitudes[1]) / max(magnitudes) if max(magnitudes) else None
    winner = None if summed["A"] == summed["B"] else min(("A", "B"), key=summed.__getitem__)
    flags = dict(both_candidates_nonzero=all(x > 0 for x in magnitudes),
        supports_different=candidates["A"]["actual_changed_ids"] != candidates["B"]["actual_changed_ids"],
        RMS_gap_within_bound=gap is not None and gap <= plan["rms_gap_max"],
        no_private_data_open_attempts=not blocked)
    once("SEALED_PAIR.json", dict(cycle_id=CYCLE, status="sealed", epoch=time.time(), UTC=stamp(),
        plan=prepared["plan"], public_packet=prepared["packet"], spec=prepared["spec"],
        sources=dict(initial=prepared["initial"], reference=prepared["reference"], initial_images=prepared["baseline"]),
        private_truth_descriptor=prepared["private_truth_descriptor"], candidates=candidates,
        payloads_before_applying=absolute(HERE / "PAYLOADS_FREEZE.json"),
        public_frame=frame, public_checks=flags,
        candidates_stage_private_read_scope="CPython opened no truth or acquisition files. Each Blender edit and render received only its own initial/saved public model. Not a host-wide sandbox.",
        ranking=dict(winner=winner, absolute_sums=summed, per_view=scores, relative_RMS_gap=gap,
            view_sample_count=plan["image_scalar_samples_per_view"], total_sample_count=plan["image_scalar_samples_total"],
            same_I_points=int(len(I)), actual_RMS_over_ell={label: row["actual_all_I_world_RMS"] / current_ell for label, row in candidates.items()}),
        wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu))
    print(dict(status="sealed", rank=winner, sums=summed, RMS_gap=gap, flags=flags))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("register", "prepare", "seal"))
    args = parser.parse_args()
    {"register": register, "prepare": prepare, "seal": seal}[args.phase]()


if __name__ == "__main__":
    main()
