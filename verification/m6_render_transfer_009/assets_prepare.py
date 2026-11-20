"""Prepare the four fixed DATA001 cases and keep evaluation inputs separate."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from background import run_job
from common import identity, measure, read, write
import numpy as np
from scipy.sparse import csr_matrix


CYCLE = "M6-RENDER-TRANSFER-009"
DATA = HERE.parent / "m6_perception_data_001"
DATA_INDEX_SHA = "42850c463ff69c2c6b546c6334b0fabc6d42a846d4fed7904e359bedb964b89e"
CONTRACT_COMMIT = "33556dceb2f4969b4d3b1bcc316de2a4b4f06215"
PAIR_POSITIONS = {"horse": 0, "face": 192}
CASES = {name + "_" + condition: (name, condition) for name in PAIR_POSITIONS for condition in ("damage", "normal")}
UNIT = "source_native_physical_length_unlabelled"
NORMAL_LIMIT_RATIO = .014506080599458708
FIT_VIEWS = ("forearm_side", "forearm_45")
FRONT = "forearm_front"
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
STRUCTURE_KEYS = ("source_ids", "matrix_world", "faces", "poly_offsets", "poly_vertices", "triangle_polygon_ids")


def absolute_identity(path):
    path = Path(path).resolve()
    return dict(identity(path), path=str(path))


def same_array(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def validate_identity(row):
    path = (HERE / row["path"]).resolve()
    actual = identity(path)
    if any(actual[key] != row[key] for key in ("sha256", "bytes")):
        raise ValueError("preparation_bound_artifact_changed_" + str(path))
    return path


def checked_json(path, data):
    if path.exists():
        if read(path) != data:
            raise ValueError("existing_preparation_metadata_changed_" + str(path))
        return
    write(path, data)


def checked_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with np.load(path, allow_pickle=False) as old:
            if set(old.files) != set(arrays) or any(not same_array(old[key], item) for key,item in arrays.items()):
                raise ValueError("existing_preparation_array_changed_" + str(path))
        return
    temp = path.with_suffix(".next.npz")
    np.savez_compressed(temp, **arrays)
    temp.replace(path)


def checked_copy(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if identity(dest)["sha256"] != identity(source)["sha256"]:
            raise ValueError("previous_public_input_copy_changed_" + str(dest))
        return
    temp = dest.with_suffix(".next.png")
    shutil.copyfile(source,temp)
    temp.replace(dest)
    if identity(dest)["sha256"] != identity(source)["sha256"]:
        raise ValueError("preparation_copy_not_exact_" + str(dest))


def load_arrays(path):
    with np.load(path, allow_pickle=False) as rows:
        return {key: rows[key] for key in rows.files}


def lookup_pair(case):
    mesh, condition = CASES[case]
    index = DATA / "DATASET_INDEX.json"
    raw = index.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DATA_INDEX_SHA:
        raise ValueError("fixed_DATA001_index_bytes_changed")
    index = json.loads(raw)
    pair_index = PAIR_POSITIONS[mesh]
    pair = index["pairs"][pair_index]
    expected_id = mesh + "_reference_roi0_c0_r0_a0_pair"
    first = next(i for i,r in enumerate(index["pairs"]) if r["group"] == mesh + "_transfer" and r["candidate_valid"] and r["usable_for_training"])
    if pair["id"] != expected_id or first != pair_index:
        raise ValueError("fixed_first_DATA001_group_pair_changed_" + case)
    observations = {item["id"]:item for item in index["observations"]}
    reference = observations[pair["normal_observation_id"]]
    current = observations[pair["damaged_observation_id"]] if condition == "damage" else reference
    if reference["id"] != mesh + "_reference_roi0_normal" or reference["state"] != "normal":
        raise ValueError("fixed_normal_observation_changed_" + case)
    if current["state"] != ("damaged" if condition == "damage" else "normal"):
        raise ValueError("fixed_current_condition_changed_" + case)
    observations = (reference,current)
    if not all(row["numerical_valid"] and row["usable_for_training"] and row["group"] == pair["group"] for row in observations):
        raise ValueError("fixed_observation_validity_or_group_changed_" + case)
    mapping = DATA / pair["region_mapping"]
    if identity(mapping)["sha256"] != pair["mapping_sha256"]:
        raise ValueError("DATA001_region_mapping_changed_" + case)
    path = DATA / "data_io.py"
    spec = importlib.util.spec_from_file_location("_transfer009_data_reader",path)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return (pair_index,pair,observations,reader,path)


def region_domains(faces, F):
    part = faces[np.isin(faces,F).all(axis=1)]
    edges, counts = np.unique(np.sort(np.concatenate((part[:,[0,1]],part[:,[1,2]],part[:,[2,0]])),axis=1),axis=0,return_counts=True)
    if not len(edges):
        raise ValueError("no_local_F_edges_for_mean_length")
    boundary = np.unique(edges[counts == 1])
    ring = np.setdiff1d(np.unique(edges[np.isin(edges,boundary).any(axis=1)]),boundary)
    editable = np.setdiff1d(F,np.union1d(boundary,ring))
    if not len(editable):
        raise ValueError("no_legal_editable_ID_for_response_or_noop")
    return edges,boundary,ring,editable


def normal_fields(vertices, faces):
    triangles = vertices[faces]
    cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    sums = np.zeros_like(vertices)
    for corner in range(3):
        np.add.at(sums, faces[:, corner], cross)
    lengths = np.linalg.norm(sums, axis=1)
    normals = np.divide(sums, lengths[:, None], out=np.zeros_like(sums), where=lengths[:, None] > 0)
    edges = np.unique(np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1), axis=0)
    adjacency = csr_matrix((np.ones(len(edges) * 2), (np.r_[edges[:, 0], edges[:, 1]], np.r_[edges[:, 1], edges[:, 0]])), shape=(len(vertices), len(vertices)))
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    neighbor = np.divide(adjacency @ normals, degree[:, None], out=np.zeros_like(normals), where=degree[:, None] > 0)
    combined = .5 * normals + .5 * neighbor
    lengths = np.linalg.norm(combined, axis=1)
    n0 = np.divide(combined, lengths[:, None], out=np.zeros_like(combined), where=lengths[:, None] > 0)
    return normals, n0


def unit(value):
    norm = np.linalg.norm(value)
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("camera_direction_unavailable")
    return value / norm


def freeze_cameras(vertices, F, normals):
    points = vertices[F]
    center = points.mean(axis=0)
    normal = unit(normals[F].mean(axis=0))
    _, _, vectors = np.linalg.svd(points - center, full_matrices=False)
    axis = vectors[0]
    if axis[np.argmax(np.abs(axis))] < 0:
        axis = -axis
    tangent = unit(axis - np.dot(axis, normal) * normal)
    distance = 2 * float(np.linalg.norm(np.ptp(vertices,axis=0)))
    scale = 1.5 * float(np.linalg.norm(np.ptp(points,axis=0)))
    directions = (normal,unit(normal + tangent),unit(normal - tangent))
    views = [dict(name=name,location=(center + distance * direction).tolist(),target=center.tolist(),
        ortho_scale=scale,resolution=[640,640]) for name,direction in zip((FRONT,*FIT_VIEWS),directions)]
    return dict(construction="007 current-only F mean, mean area-weighted vertex normal, signed PCA axis projected to tangent, n/n+u/n-u, 1.5 F bbox diagonal orthographic scale",
        F_points=len(F),unit=UNIT,center=center.tolist(),mean_unit_vertex_normal=normal.tolist(),
        PCA_first_axis_positive_max_abs=axis.tolist(),tangent=tangent.tolist(),distance=distance,local_scale=scale,
        views=views,private_target_or_mask_from_camera=False)


def live_blender_job(job_dir):
    command = "Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object Name -eq 'blender.exe' | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    proc = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",command],capture_output=True,
        check=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    if not proc.stdout.strip():
        return False
    rows = json.loads(proc.stdout)
    if isinstance(rows,dict):
        rows = [rows]
    return any(str(job_dir).casefold() in (row.get("CommandLine") or "").casefold() for row in rows)


def validate_receipt(phase, result, job):
    receipt = result["receipt"]
    if phase == "build":
        if receipt["status"] != "saved" or validate_identity(receipt["output_blend"]) != Path(job["output_blend"]):
            raise ValueError("preparation_build_receipt_mismatch")
        if validate_identity(receipt["input_packet"]) != Path(job["base_npz"]):
            raise ValueError("preparation_build_seed_mismatch")
    elif phase == "read":
        if (receipt["status"] != "read_actual_saved_blend" or not receipt["input_unchanged"]
                or receipt["writer_arrays_or_receipts_read"] or validate_identity(receipt["input_blend"]) != Path(job["current_blend"])
                or validate_identity(receipt["readback_npz"]) != Path(job["readback_npz"])
                or validate_identity(receipt["scene_signature_json"]) != Path(job["scene_signature_json"])):
            raise ValueError("preparation_read_receipt_mismatch")
    elif phase == "render":
        if (receipt["status"] != "rendered_actual_saved_full_character" or receipt["scene_changes_saved"]
                or receipt["geometry_scale"] != 1. or receipt["displacement_scale"] != 1.
                or validate_identity(receipt["current_blend"]) != Path(job["current_blend"])
                or [row["specification"] for row in receipt["views"]] != job["views"]):
            raise ValueError("preparation_render_receipt_mismatch")
        for image in receipt["views"]:
            if validate_identity(image["image"]).parent != Path(job["output_dir"]):
                raise ValueError("preparation_render_image_outside_bound_output")
    if (read(result["receipt_path"]) != receipt
            or identity(Path(result["receipt_path"]).parent/"job.json") != result["job"]):
        raise ValueError("preparation_monitor_and_subjob_receipts_differ")


def execute(case, role, phase, directory, script, make_job):
    prefix = "prep_" + case + "_" + role + "_" + phase
    history = []
    for ordinal in range(100):
        tag = str(ordinal).zfill(2)
        label = prefix + "_" + tag
        job_dir = HERE / "private/jobs" / label
        output = directory / phase / tag
        job = make_job(output)
        run_path, job_path = job_dir/"run.json", job_dir/"job.json"
        if not job_dir.exists():
            output.mkdir(parents=True,exist_ok=True)
            result = run_job(script,job,label)
            validate_receipt(phase,result,job)
            return dict(result=result,output=output,reused=False,history=history)
        if not job_path.exists():
            raise RuntimeError("prior_preparation_job_missing_immutable_input_" + label)
        actual = read(job_path)
        expected = dict(job,receipt_path=str(job_dir/"receipt.json"))
        if actual != expected:
            raise ValueError("prior_preparation_job_binding_changed_" + label)
        if run_path.exists():
            result = read(run_path)
            if result["process"]["returncode"] == 0 and result.get("receipt") is not None:
                validate_receipt(phase,result,job)
                return dict(result=result,output=output,reused=True,history=history)
        if live_blender_job(job_dir):
            raise RuntimeError("owned_preparation_worker_still_running_" + label)
        old = [absolute_identity(file) for file in output.rglob("*") if file.is_file()]
        history.append(dict(label=label,verified_no_live_worker=True,partial_artifacts=old,
            observed_run=absolute_identity(run_path) if run_path.exists() else None))
        if phase == "build" and Path(job["output_blend"]).is_file():
            # The caller will require an independent read and exact seed-native comparison.
            model = absolute_identity(job["output_blend"])
            return dict(result=None,output=output,reused=True,history=history,already_saved=model)
    raise RuntimeError("exhausted_unique_preparation_attempt_names")


def role_mesh(case, role, folder, source, F, source_path):
    seed = folder/"seed.npz"
    checked_npz(seed,vertices=source["vertices"],faces=source["faces"],F_source_ids=F)
    shared = dict(object_name="surface",source_original=str(source_path),base_npz=str(seed))
    built = execute(case,role,"build",folder,"blender_build.py",lambda out:
        dict(shared,current_blend=str(out/"model.blend"),output_blend=str(out/"model.blend"),operation="create_baseline"))
    path = built["output"]/"model.blend"
    model = absolute_identity(path)
    reader = execute(case,role,"read",folder,"blender_read.py",lambda out:dict(shared,current_blend=str(path),
        expected_input_sha256=model["sha256"],readback_npz=str(out/"readback.npz"),scene_signature_json=str(out/"scene.json")))
    arrays = load_arrays(reader["output"]/"readback.npz")
    if not same_array(arrays["vertices_local"],source["vertices"].astype(np.float32)):
        raise ValueError("readback_native_coordinates_differ_from_DATA001_seed_" + case + "_" + role)
    if not np.array_equal(arrays["faces"],source["faces"]):
        raise ValueError("readback_faces_differ_from_DATA001_seed_" + case + "_" + role)
    if not np.array_equal(arrays["source_ids"],np.arange(len(arrays["vertices_world"]))):
        raise ValueError("readback_source_ID_order_differ_from_DATA001_" + case + "_" + role)
    return arrays, model, built, reader


def describe_job(item):
    result = item["result"]
    if result is None:
        return dict(reused_prior_saved_model=item["already_saved"], prior_attempts=item["history"])
    return dict(label=result["label"],phase=result["script"]["path"],worker=result["script"],
        command=result["job"],wall_s=result["wall_s"],process=result["process"],
        receipt=absolute_identity(result["receipt_path"]),reused=item["reused"],prior_attempts=item["history"])


def prepare(case):
    started,cpu = time.perf_counter(),time.process_time()
    frozen = read("SOURCE_FREEZE.json")
    if frozen["status"] != "sources_frozen_after_cat_regressions_before_new_preparation" or list(CASES) != frozen["case_ids"]:
        raise ValueError("approved_common_inputs_require_cat_regression_source_freeze")
    for row in frozen["files"]:
        validate_identity(row)
    case_dir = HERE/"private/cases"/case
    prep_dir = HERE/"private/preparation"/case
    summary_path = HERE/("PREPARATION_"+case+".json")
    prepared_path = prep_dir/"PREPARED.json"
    if prepared_path.exists():
        summary = read(prepared_path)
        for item in summary["bound_outputs"]:
            validate_identity(item)
        print(json.dumps(dict(case_id=case,status="preparation_reused",new_Blender_processes=0)),flush=True)
        return

    timer = {}
    with measure(timer,"source_and_domain_binding"):
        pair_index,pair,observations,reader,reader_path = lookup_pair(case)
        sources = [reader.read_current(row) for row in observations]
        F = np.sort(sources[1]["region_source_ids"].astype(np.int64))
        if len(np.unique(F)) != pair["F_count"] or not np.array_equal(F,np.sort(sources[0]["region_source_ids"])):
            raise ValueError("fixed_DATA001_F_domain_is_inconsistent")
        if not np.array_equal(sources[0]["faces"],sources[1]["faces"]):
            raise ValueError("DATA001_observations_disagree_on_topology")
        source_path = DATA / observations[1]["input"]["base_mesh"]
        source_files = [absolute_identity(path) for path in sorted({DATA / val for row in observations for val in row["input"].values()}
            | {DATA/"DATASET_INDEX.json",reader_path})]

    scene_rows, jobs = {}, []
    with measure(timer,"independent_save_and_read"):
        for role,source in zip(("normal","current"),sources):
            folder = prep_dir / ("r" if role == "normal" else "c")
            arrays, model, built, disk = role_mesh(case,role,folder,source,F,source_path)
            scene_rows[role] = dict(arrays=arrays,model=model,disk=disk)
            jobs.extend((built,disk))

    with measure(timer,"local_domains_and_matched_cameras"):
        ref,current = [scene_rows[role]["arrays"] for role in ("normal","current")]
        for key in STRUCTURE_KEYS:
            if not same_array(ref[key],current[key]):
                raise ValueError("preparation_reference_and_current_structure_differs_" + key)
        V = current["vertices_world"]
        faces = current["faces"]
        edges,B0,B1,I = region_domains(faces,F)
        ell = float(np.linalg.norm(V[edges[:,0]]-V[edges[:,1]],axis=1).mean())
        if not np.isfinite(ell) or ell <= 0:
            raise ValueError("actual_current_ell_invalid")
        normals,n0 = normal_fields(V,faces)
        packet_path = case_dir/"input/current.npz"
        checked_npz(packet_path,**current,F_source_ids=F,I_ids=I,
            protected_ids=np.setdiff1d(current["source_ids"],I),B0_ids=B0,B1_ids=B1,
            local_edges=edges,normals=normals,n0=n0)
        cameras = freeze_cameras(V,F,normals)
        views = cameras["views"]
        fit_views = [view for view in views if view["name"] in FIT_VIEWS]
        private_cameras = prep_dir/"CAMERAS.json"
        checked_json(private_cameras,dict(cameras,initial_packet=absolute_identity(packet_path)))
        initial_model = scene_rows["current"]["model"]
        initial_scene = absolute_identity(scene_rows["current"]["disk"]["output"]/"scene.json")
        spec_path = case_dir/"input/spec.json"
        spec = dict(case_id=case,unit=UNIT,object_name="surface",source_original=initial_model["path"],
            base_blend_path=initial_model["path"],initial_npz=str(packet_path),baseline_scene=initial_scene["path"],ell=ell,
            max_operation_displacement_m=ell,max_cumulative_displacement_m=ell,max_displacement=ell,
            world_preservation_tol=float(8 * np.finfo(np.float32).eps * np.max(np.abs(V))),
            normal_editable_RMS_limit_over_ell=NORMAL_LIMIT_RATIO,normal_editable_RMS_limit=ell*NORMAL_LIMIT_RATIO,
            require_scene_preservation=True,geometry_gates={},quality_gate={},render_views=fit_views,
            legacy_key_units="Historical _m fields use source-native units with no physical length conversion.")
        checked_json(spec_path,spec)
        initial = dict(blend=initial_model,packet=absolute_identity(packet_path),scene=initial_scene,spec=absolute_identity(spec_path))

    with measure(timer,"independent_reference_and_baseline_renders"):
        public_images = {role:[] for role in scene_rows}
        private_images = {role:[] for role in scene_rows}
        render_receipts = {}
        for role,record in scene_rows.items():
            directory = prep_dir/("r" if role == "normal" else "c")
            model = record["model"]
            render = execute(case,role,"render",directory,"blender_render.py",lambda out:
                dict(object_name="surface",source_original=str(source_path),current_blend=model["path"],output_dir=str(out/"images"),views=views))
            jobs.append(render)
            receipt = render["result"]["receipt"]
            render_receipts[role] = absolute_identity(render["result"]["receipt_path"])
            for view in receipt["views"]:
                name = view["specification"]["name"]
                row = dict(view["image"],role=role+"_"+name,camera={key:view[key] for key in CAMERA_KEYS})
                private_images[role].append(row)
                if name in FIT_VIEWS:
                    dest = case_dir/"input/png"/("r" if role=="normal" else "c")/(name+".png")
                    checked_copy(Path(row["path"]),dest)
                    public_images[role].append(dict(row,**absolute_identity(dest)))
        if any(a["camera"] != b["camera"] for a,b in zip(private_images["normal"],private_images["current"])):
            raise ValueError("independently_rendered_exact_cameras_do_not_match")

    with measure(timer,"private_target_seal_and_public_input_inventory"):
        target_path = prep_dir/"target.npz"
        original_damage = np.flatnonzero(np.any(sources[1]["vertices"] != sources[0]["vertices"],axis=1))
        saved_damage = np.flatnonzero(np.any(V != ref["vertices_world"],axis=1))
        if len(original_damage) != observations[1].get("true_support_points",0) or not np.isin(original_damage,F).all():
            raise ValueError("DATA001_registered_original_support_count_or_F_domain_changed")
        if not np.isin(saved_damage,original_damage).all():
            raise ValueError("native_quantization_introduces_unregistered_support")
        checked_npz(target_path,clean_vertices_world=ref["vertices_world"],initial_vertices_world=V,source_ids=current["source_ids"],
            F_source_ids=F,I_ids=I,support_ids=original_damage)
        eval_path = prep_dir/"EVALUATION_INPUTS.json"
        condition = observations[1]["state"]
        checked_json(eval_path,dict(cycle_id=CYCLE,case_id=case,lineage_group=pair["group"],condition=condition,initial=initial,
            unit=UNIT,ell=ell,views=views,images=private_images,target=absolute_identity(target_path),
            reference=dict(blend=scene_rows["normal"]["model"],reader_receipt=absolute_identity(scene_rows["normal"]["disk"]["result"]["receipt_path"]),
                render_receipt=render_receipts["normal"]),
            baseline=dict(blend=initial_model,reader_receipt=absolute_identity(scene_rows["current"]["disk"]["result"]["receipt_path"]),
                render_receipt=render_receipts["current"]),
            scoring_source="Normal target and initial coordinates come from independent saved Blender readback. Support is the pre-f32 DATA001 true nonzero set verified against the fixed observation count.",
            quantization=dict(source_support_points=len(original_damage),saved_nonzero_points=len(saved_damage),
                source_points_quantized_to_zero=np.setdiff1d(original_damage,saved_damage).tolist(),
                support_outside_I_count=int((~np.isin(original_damage,I)).sum())),
            scope="Prepared within isolated data construction. Open only after all four proposal outcomes are frozen. No holdout pixel evaluation performed."))
        binding = dict(cycle_id=CYCLE,case_id=case,lineage_group=pair["group"],condition=condition,
            source_commit=CONTRACT_COMMIT,unit=UNIT,ell=ell,view_names=list(FIT_VIEWS),views=fit_views,
            initial=initial,original=initial_model,images=public_images,domains=dict(F=len(F),I=len(I),B0=len(B0),B1=len(B1)),
            renderer=absolute_identity(HERE/"blender_render.py"),
            correspondence_reference=absolute_identity(HERE.parent/"m6_calibration_transfer_007/correspondence.py"),
            RGB_decoder_reference=absolute_identity(HERE.parent/"m6_calibration_transfer_007/image_inputs.py"),
            probe_RGB_decoder_reference=absolute_identity(HERE.parent/"m6_render_response_008/fast_png.py"),
            scope="Actual current blend, current geometry and edit boundary, two matched oblique reference/current PNG pairs only.")
        inputs_path = case_dir/"INPUTS.json"
        checked_json(inputs_path,binding)

    outputs = [absolute_identity(inputs_path),absolute_identity(eval_path),absolute_identity(private_cameras),
               absolute_identity(target_path),*initial.values(),
               *[row for images in public_images.values() for row in images],
               *[row for images in private_images.values() for row in images],
               *render_receipts.values(),
               *[scene_rows[role]["model"] for role in scene_rows]]
    summary = dict(cycle_id=CYCLE,case_id=case,status="prepared",lineage_group=pair["group"],condition=condition,
        source_pair=pair["id"],source_pair_index=pair_index,source_observations=[row["id"] for row in observations],
        source_files=source_files,unit=UNIT,ell=ell,domains=binding["domains"],source_points=len(V),triangles=len(faces),
        new_Blender_processes=sum(not job["reused"] for job in jobs),
        independent_saved_role_models=True,independent_rendered_roles=True,prepared_images=6,
        duplicated_oblique_input_images=4,bound_outputs=outputs,jobs=[describe_job(job) for job in jobs],
        input_binding=absolute_identity(inputs_path),evaluation_binding=absolute_identity(eval_path),
        timings=timer,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
        held_out_front_opened_for_metrics=False,private_restoration_metrics_computed=False)
    write(prepared_path,summary)
    write(summary_path,{key:value for key,value in summary.items()
        if key not in ("bound_outputs","jobs","source_files","evaluation_binding")})
    print(json.dumps({key:summary[key] for key in ("case_id","status","new_Blender_processes","prepared_images","wall_s","CPU_s")}),flush=True)


def self_test():
    faces = np.array([[0,1,2],[0,2,3],[0,3,4],[0,4,1]])
    # Opening an induced F patch plus one adjoining editable vertex can exhaust I;
    # this explicit small degenerate-for-edit case must fail rather than invent an ID.
    try:
        region_domains(faces,np.arange(5))
    except ValueError as error:
        if str(error) != "no_legal_editable_ID_for_response_or_noop":
            raise
    else:
        raise ValueError("expected_empty_editable_fixture_to_fail")
    side=9
    vertices=np.array([[x,y,0.] for y in range(side) for x in range(side)])
    triangles=[]
    for y in range(side-1):
        for x in range(side-1):
            i=side*y+x
            triangles.extend(((i,i+1,i+side+1),(i,i+side+1,i+side)))
    T=np.array(triangles)
    F=np.arange(len(vertices))
    edges,B0,B1,I=region_domains(T,F)
    assert len(edges)==208 and len(B0)==32 and len(B1)==24 and len(I)==25
    normal,_=normal_fields(vertices,T)
    assert np.array_equal(normal,np.repeat([[0.,0.,1.]],len(F),axis=0))
    cams=freeze_cameras(vertices,F,normal)
    assert [view["name"] for view in cams["views"]]==[FRONT,*FIT_VIEWS]
    assert all(view["target"]==[4.,4.,0.] for view in cams["views"])
    assert all(view["resolution"]==[640,640] for view in cams["views"])
    print("preparation synthetic domain/two-ring/camera checks passed",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=(*CASES,"self-test"))
    case=parser.parse_args().case
    if case=="self-test":
        self_test()
    else:
        prepare(case)


if __name__=="__main__":
    main()
