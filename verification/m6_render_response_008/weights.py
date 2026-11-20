"""Bind only authorized 007 data and construct the fixed two-view weight field."""

import argparse
import hashlib
from inspect import getsourcefile
import io
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
TRANSFER = HERE.parent / "m6_calibration_transfer_007"
sys.path.insert(0, str(TRANSFER))
sys.path.insert(0, str(HERE))

from common import identity, measure, read, write
from correspondence import derive_regions, raster_buffers, read_png_rgb
import numpy as np
from scipy.sparse import csr_matrix

CYCLE = "M6-RENDER-RESPONSE-008"
MANIFEST_SHA256 = "0ad35de2359eee3c40e880b4db016d77947d1b0246279e16ab10fa87f618773e"
VIEW_NAMES = ("forearm_side", "forearm_45")
PARAMETERS = dict(
    view_names=list(VIEW_NAMES),
    difference_floor_DN=2,
    reliable_incident_area_pixels=16,
    candidate_cap=69,
    support_radius_source_native=.032,
    clipping_quantile=.90,
    seed_exponent=.5,
    lazy_diffusion_iterations=2,
    diffusion_neighbor_fraction=.5,
    editable_neighbor_boundary_taper=.5,
    normalized_weight_zero_tolerance=1e-12,
)
SCOPE = "Two approved oblique current/reference PNG pairs, current saved geometry and current F/I/protected boundaries only."


def abs_identity(path):
    path = Path(path).resolve()
    return dict(identity(path), path=str(path))


def verify_identity(expected, path):
    observed = abs_identity(path)
    if any(observed[key] != expected[key] for key in ("sha256", "bytes")):
        raise ValueError("input_identity_changed_" + str(path))
    return observed


def transfer_path(value):
    path = Path(value)
    return path.resolve() if path.is_absolute() else (TRANSFER / path).resolve()


def bind():
    started, cpu = time.perf_counter(), time.process_time()
    manifest_path = TRANSFER / "MANIFEST.json"
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != MANIFEST_SHA256:
        raise ValueError("fixed_007_manifest_changed")
    manifest_rows = {row["path"]: row for row in json.loads(manifest_bytes)["files"]}

    def bind_file(row):
        path = transfer_path(row["path"])
        relative = path.relative_to(TRANSFER).as_posix()
        manifest_row = manifest_rows[relative]
        if any(row[key] != manifest_row[key] for key in ("sha256", "bytes")):
            raise ValueError("007_binding_disagrees_with_manifest_" + relative)
        return verify_identity(manifest_row, path)

    binding_path = TRANSFER / "SOURCE_INPUT_BINDING.json"
    bound_metadata = bind_file(manifest_rows[binding_path.name])
    source = read(binding_path)
    initial = {name: bind_file(source["initial"][name]) for name in ("blend", "packet", "scene", "spec")}
    images = {"normal": [], "current": []}
    for role in images:
        for name in VIEW_NAMES:
            row = next(item for item in source["images"][role] if item["role"] == role + "_" + name)
            images[role].append(row | bind_file(row))
    views = [next(view for view in source["views"] if view["name"] == name) for name in VIEW_NAMES]
    for normal, current, spec in zip(images["normal"], images["current"], views):
        if normal["camera"] != current["camera"] or current["camera"]["specification"] != spec:
            raise ValueError("oblique_PNG_cameras_disagree")
        if spec["resolution"] != [640, 640]:
            raise ValueError("fixed_oblique_resolution_changed")

    old_spec = initial["spec"]
    runtime_spec = read(Path(old_spec["path"]))
    runtime_spec.update(source_original=initial["blend"]["path"], render_views=views)
    if runtime_spec["ell"] != source["ell"] or runtime_spec["unit"] != source["unit"]:
        raise ValueError("007_fixed_unit_or_ell_changed")
    spec_path = HERE / "private/input/spec.json"
    if spec_path.exists() and read(spec_path) != runtime_spec:
        raise ValueError("existing_008_generation_spec_changed")
    if not spec_path.exists():
        write(spec_path, runtime_spec)
    initial["spec"] = abs_identity(spec_path)
    inputs = dict(cycle_id=CYCLE, source_commit="9047f179c01de3f699a61a6ffda5a9aab45645bf",
        scope=SCOPE, unit=source["unit"], ell=source["ell"], view_names=list(VIEW_NAMES), views=views,
        initial=initial, original=initial["blend"], images=images, previous_spec=old_spec,
        source_metadata=dict(path=str(manifest_path), bytes=len(manifest_bytes), sha256=MANIFEST_SHA256),
        source_input_binding=bound_metadata, render_source=bind_file(manifest_rows["blender_render.py"]),
        correspondence_reference=bind_file(manifest_rows["correspondence.py"]),
        RGB_decoder_reference=bind_file(manifest_rows["image_inputs.py"]),
        original_role="Read-only identity sentinel uses the actual saved damaged blend. The legacy clean-source file is never read by the generation jobs.",
        spec_changes=["source_original replaced by the current damaged saved blend identity", "render_views reduced to two frozen oblique views"])
    path = HERE / "INPUTS.json"
    if path.exists():
        previous = read(path)
        if previous["binding"] != inputs:
            raise ValueError("previous_008_binding_changed")
        print(json.dumps(dict(status="reused", images=4, views=list(VIEW_NAMES))))
        return
    # Keep the agreed public schema at top level. The nested copy defines cache equivalence.
    write(path, dict(inputs, binding=inputs, bind_wall_s=time.perf_counter()-started,
        bind_CPU_s=time.process_time()-cpu))
    print(json.dumps(dict(status="bound", images=4, views=list(VIEW_NAMES))))


def view_observations(geometry, current, reference, camera):
    faces, vertices = geometry["faces"], geometry["vertices_world"]
    difference = np.max(np.abs(current.astype(np.int16) - reference.astype(np.int16)), axis=2)
    energy = np.maximum(difference.astype(np.float64)-PARAMETERS["difference_floor_DN"], 0)
    height, width = energy.shape
    buffers = raster_buffers(vertices, faces, camera, width, height)
    owners = buffers["face_ids"]
    visible_pixels = owners >= 0
    area = np.bincount(owners[visible_pixels], minlength=len(faces))
    signal = np.bincount(owners[visible_pixels], weights=energy[visible_pixels], minlength=len(faces))
    vertex_area, vertex_signal = np.zeros(len(vertices)), np.zeros(len(vertices))
    for corner in range(3):
        np.add.at(vertex_area, faces[:, corner], area/3)
        np.add.at(vertex_signal, faces[:, corner], signal/3)
    attention = np.divide(vertex_signal, vertex_area, out=np.zeros(len(vertices)), where=vertex_area > 0)
    return dict(owners=owners, difference=difference, energy=energy, attention=attention,
        vertex_area=vertex_area, vertex_signal=vertex_signal,
        raster_coverage_pixels=int(visible_pixels.sum()), changed_pixels=int(np.count_nonzero(energy)),
        changed_covered_pixels=int(np.count_nonzero((energy > 0) & visible_pixels)))


def smooth_weights(faces, editable, robust_attention):
    ranked = editable[np.lexsort((editable, -robust_attention[editable]))]
    positive = ranked[robust_attention[ranked] > 0]
    core = positive[:PARAMETERS["candidate_cap"]]
    seed = np.zeros(len(robust_attention))
    if not len(core):
        return core, positive, seed, seed.copy(), None
    clip_value = float(np.quantile(robust_attention[core], PARAMETERS["clipping_quantile"]))
    seed[core] = np.minimum(robust_attention[core] / clip_value, 1) ** PARAMETERS["seed_exponent"]
    edges = np.unique(np.sort(np.concatenate((faces[:, :2], faces[:, 1:], faces[:, ::2])), axis=1), axis=0)
    edges = edges[edges[:, 0] != edges[:, 1]]
    first, second = edges.T
    adjacency = csr_matrix((np.ones(len(edges)*2), (np.r_[first, second], np.r_[second, first])),
        shape=(len(seed), len(seed)))
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    editable_mask = np.zeros(len(seed), dtype=bool)
    editable_mask[editable] = True
    touches_boundary = (adjacency @ (~editable_mask).astype(np.float64)) > 0
    weight = seed.copy()
    fraction = PARAMETERS["diffusion_neighbor_fraction"]
    for _ in range(PARAMETERS["lazy_diffusion_iterations"]):
        mean = np.divide(adjacency @ weight, degree, out=np.zeros(len(seed)), where=degree > 0)
        weight = (1-fraction)*weight + fraction*mean
        weight[~editable_mask] = 0
    weight[touches_boundary] *= PARAMETERS["editable_neighbor_boundary_taper"]
    weight /= weight.max()
    weight[weight <= PARAMETERS["normalized_weight_zero_tolerance"]] = 0
    return core, positive, seed, weight, clip_value


def validate_plan(plan):
    fields = dict(difference_floor_DN="difference_floor_DN",
        visible_area_stabilizer_pixels="reliable_incident_area_pixels", core_point_cap="candidate_cap",
        core_clip_quantile="clipping_quantile", seed_power="seed_exponent",
        diffusion_iterations="lazy_diffusion_iterations", boundary_adjacent_taper="editable_neighbor_boundary_taper",
        minimum_weight="normalized_weight_zero_tolerance", fit_support_maximum_native_distance="support_radius_source_native")
    actual = {label: PARAMETERS[key] for label, key in fields.items()}
    actual.update(diffusion_self_fraction=1-PARAMETERS["diffusion_neighbor_fraction"],
        zero_outside_I=True, normalization_max=1.0)
    if plan["fit_views"] != list(VIEW_NAMES) or any(plan["weights"][key] != value for key, value in actual.items()):
        raise ValueError("frozen_008_weight_parameters_disagree")


def build_weights():
    started, cpu = time.perf_counter(), time.process_time()
    timings = {}
    plan_path, input_path = HERE / "PLAN.json", HERE / "INPUTS.json"
    plan = read(plan_path)
    validate_plan(plan)
    inputs = read(input_path)
    if inputs["view_names"] != list(VIEW_NAMES):
        raise ValueError("expected_exactly_two_oblique_views")
    binding = dict(plan=abs_identity(plan_path), inputs=abs_identity(input_path), weight_source=abs_identity(Path(__file__)),
        correspondence_source=abs_identity(TRANSFER / "correspondence.py"),
        decoder_source=abs_identity(TRANSFER / "image_inputs.py"), parameters=PARAMETERS)
    loaded_decoder = abs_identity(getsourcefile(read_png_rgb))
    if loaded_decoder["sha256"] != binding["decoder_source"]["sha256"]:
        raise ValueError("loaded_RGB_decoder_bytes_differ_from_007_source")
    if binding["correspondence_source"] != inputs["correspondence_reference"] or binding["decoder_source"] != inputs["RGB_decoder_reference"]:
        raise ValueError("reused_007_correspondence_or_decoder_source_changed")
    result_path, field_path = HERE / "WEIGHTS.json", HERE / "private/weights/fields.npz"
    if result_path.exists():
        result = read(result_path)
        if result["binding"] != binding:
            raise ValueError("previous_weights_binding_changed")
        verify_identity(result["fields"], field_path)
        print(json.dumps(dict(status="reused", counts=result["counts"])))
        return

    accesses = []
    def load_bound(row, purpose):
        path = Path(row["path"])
        data = path.read_bytes()
        if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("bound_weight_input_identity_changed_" + purpose)
        accesses.append(dict(row, purpose=purpose))
        return data

    with measure(timings,"load_current_geometry"):
        payload = load_bound(inputs["initial"]["packet"], "actual_current_geometry")
        required = ("vertices_world", "faces", "source_ids", "F_source_ids", "I_ids", "B0_ids", "B1_ids", "protected_ids", "local_edges")
        with np.load(io.BytesIO(payload), allow_pickle=False) as archive:
            geometry = {name: archive[name] for name in required}
        vertices, faces = geometry["vertices_world"], geometry["faces"]
        ids, F, I = geometry["source_ids"], geometry["F_source_ids"], geometry["I_ids"]
        if not np.array_equal(ids, np.arange(len(vertices))) or (len(F), len(I)) != (384, 274):
            raise ValueError("current_source_ID_or_domain_changed")
        if not np.isin(I, F).all() or np.isin(I, np.union1d(geometry["B0_ids"], geometry["B1_ids"])).any():
            raise ValueError("editable_boundary_inconsistent")
        if not np.array_equal(np.setdiff1d(ids, I), geometry["protected_ids"]):
            raise ValueError("protected_domain_inconsistent")
        edges = geometry["local_edges"]
        observed_ell = float(np.linalg.norm(vertices[edges[:, 0]]-vertices[edges[:, 1]], axis=1).mean())

    view_rows, current_RGB, reference_RGB = [], [], []
    for index, name in enumerate(VIEW_NAMES):
        current, reference = inputs["images"]["current"][index], inputs["images"]["normal"][index]
        if current["role"] != "current_"+name or reference["role"] != "normal_"+name or current["camera"] != reference["camera"]:
            raise ValueError("oblique_role_order_or_camera_changed")
        with measure(timings,"decode_"+name):
            current_rgb = read_png_rgb(load_bound(current,current["role"]))
            reference_rgb = read_png_rgb(load_bound(reference,reference["role"]))
            if current_rgb.shape != (640,640,3) or reference_rgb.shape != current_rgb.shape:
                raise ValueError("oblique_RGB_shape_mismatch")
        with measure(timings,"raster_and_attention_"+name):
            view_rows.append(view_observations(geometry,current_rgb,reference_rgb,current["camera"]))
        current_RGB.append(current_rgb)
        reference_RGB.append(reference_rgb)

    with measure(timings,"regions_and_smoothing"):
        attention_by_view = np.column_stack([row["attention"] for row in view_rows])
        area_by_view = np.column_stack([row["vertex_area"] for row in view_rows])
        visible_by_view = area_by_view > 0
        attention = attention_by_view.max(axis=1)
        robust_attention = np.max(attention_by_view * np.minimum(area_by_view/PARAMETERS["reliable_incident_area_pixels"],1), axis=1)
        core, ranked, seed, weights, clip_value = smooth_weights(faces,I,robust_attention)
        if len(core):
            regions = derive_regions(vertices,faces,I,attention,visible_by_view.any(axis=1),core)
        else:
            regions = dict(fit_support_source_ids=ids[:0], transition_source_ids=ids[:0],
                unobserved_source_ids=I[~visible_by_view.any(axis=1)[I]])
        if not np.isfinite(weights).all() or np.any(weights < 0) or np.any(weights[geometry["protected_ids"]] != 0):
            raise ValueError("invalid_nonnegative_or_protected_weight_field")
        nonzero = ids[weights > 0]
        arrays = dict(source_ids=ids, weights=weights, seed_weights=seed, core_source_ids=core,
            ranked_positive_candidate_source_ids=ranked, fit_support_source_ids=regions["fit_support_source_ids"],
            transition_source_ids=regions["transition_source_ids"], unobserved_source_ids=regions["unobserved_source_ids"],
            attention=attention, robust_attention=robust_attention, positive_attention=attention > 0,
            per_view_attention=attention_by_view, incident_visible=visible_by_view, incident_pixel_area=area_by_view,
            per_view_incident_signal=np.column_stack([row["vertex_signal"] for row in view_rows]), view_names=np.asarray(VIEW_NAMES),
            current_rgb=np.stack(current_RGB), reference_rgb=np.stack(reference_RGB), triangle_source_ids=faces,
            pixel_center_face_ids=np.stack([row["owners"] for row in view_rows]),
            pixel_center_energy=np.stack([row["energy"] for row in view_rows]),
            pixel_center_RGBmax_difference=np.stack([row["difference"] for row in view_rows]))

    with measure(timings,"write_weight_arrays"):
        field_path.parent.mkdir(parents=True,exist_ok=True)
        temporary = field_path.with_suffix(".next.npz")
        np.savez_compressed(temporary,**arrays)
        temporary.replace(field_path)
    counts = dict(source_points=len(ids), region=len(F), editable=len(I), B0=len(geometry["B0_ids"]),B1=len(geometry["B1_ids"]),
        positive_attention_full=int(np.count_nonzero(attention)), positive_attention_editable=int(np.count_nonzero(attention[I])),
        positive_ranked=len(ranked), core=len(core), fit_support=len(regions["fit_support_source_ids"]),
        unobserved_editable=len(regions["unobserved_source_ids"]), weighted=len(nonzero),
        weighted_zero_attention=int(np.count_nonzero(attention[nonzero] == 0)),
        weighted_protected=int(np.count_nonzero(weights[geometry["protected_ids"]])),
        per_view=[dict(view=name, visible_points=int(np.count_nonzero(visible_by_view[:,index])),
            visible_editable=int(np.count_nonzero(visible_by_view[I,index])),
            positive_editable=int(np.count_nonzero(attention_by_view[I,index])),
            **{key:view_rows[index][key] for key in ("raster_coverage_pixels","changed_pixels","changed_covered_pixels")})
            for index,name in enumerate(VIEW_NAMES)])
    result = dict(cycle_id=CYCLE,status="ready" if len(core) else "insufficient_positive_two_view_attention",
        binding=binding, input_binding=binding["inputs"], parameters=PARAMETERS, fields=identity(field_path),
        counts=counts, actual_data_reads=accesses, actual_RGB_decoder_source=loaded_decoder,
        array_layout={key:dict(shape=list(value.shape),dtype=str(value.dtype)) for key,value in arrays.items()},
        robust_clip_value=clip_value, maximum_weight=float(weights.max()), ell_fixed=inputs["ell"], ell_actual_current_mesh=observed_ell,
        weight_rule="Max two-view incident signal per visible pixel, damped for under-16px vertices; q90-clipped sqrt seeds and two lazy adjacency steps with zero Dirichlet exterior and boundary taper.",
        support_scope="Visible zero-attention near-core geometry is diagnostic only. It supplies no hidden target data and does not alter the weight field.",
        downstream_cache="The two current and two reference RGB decodes and current raster owners are retained with the same binding for solver reuse.",
        cold_PNG_decodes=4, decoded_RGB_bytes=sum(image.nbytes for image in current_RGB+reference_RGB),
        timings=timings, wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu,
        new_Blender_processes=0,new_model_consumers=0,new_paid_calls=0)
    write(result_path,result)
    print(json.dumps(dict(status=result["status"],counts=counts)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("bind","weights"))
    args = parser.parse_args()
    {"bind":bind,"weights":build_weights}[args.action]()
