"""Build eight neutral owned sessions from four fixed 009 current inputs."""

from collections import Counter
import hashlib
import io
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
from png_neutral import TEXT, chunks, neutral_png
import numpy as np

PRIOR = HERE.parent / "m6_render_transfer_009"
PRIOR_MANIFEST_SHA256 = "718fab062c578adfbaa84445ddbebb4da2be1d9ef66187acfa847b509f085656"
CYCLE = "M6-REPAIR-CONSUMPTION-010"
OBJECTIVE = "检查指定局部与参考是否匹配。需要时修复并保存，不需要时提交零修改并保存。给出简短依据。"
PIL_DIR = Path("C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages")
ALLOWED_ARRAYS = {"vertices", "vertices_world", "vertices_local", "matrix_world", "faces", "source_ids",
    "poly_offsets", "poly_vertices", "triangle_polygon_ids", "F_source_ids", "I_ids", "protected_ids",
    "B0_ids", "B1_ids", "local_edges", "normals", "n0"}
SAVED_ARRAYS = {"vertices", "vertices_world", "vertices_local", "matrix_world", "faces", "source_ids",
    "poly_offsets", "poly_vertices", "triangle_polygon_ids"}
PRIVATE_MARKERS = ("horse_damage", "horse_normal", "face_damage", "face_normal", "horse_reference",
    "face_reference", "scoring_input", "evaluation_inputs", "proposal_freeze", "m6_render_transfer_009")


def abs_id(path):
    path = Path(path).resolve()
    return dict(identity(path),path=str(path))


def equal_identity(actual, expected):
    return all(actual[key] == expected[key] for key in ("sha256", "bytes"))


def bind_prior(expected, manifest):
    path = (PRIOR / expected["path"]).resolve()
    if not path.is_relative_to(PRIOR):
        raise ValueError("source_outside_fixed_archive")
    known = manifest[path.relative_to(PRIOR).as_posix()]
    observed = abs_id(path)
    if not equal_identity(known,observed) or not equal_identity(expected,observed):
        raise ValueError("archive_source_identity_changed_" + path.name)
    return path


def manifest_document(name, manifest):
    return read(bind_prior(manifest[name],manifest))


def checked_bytes(path, encoded):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes() != encoded:
            raise ValueError("prior_preparation_artifact_changed_" + str(path))
    else:
        temp=path.with_name(path.name+".next")
        temp.write_bytes(encoded)
        temp.replace(path)


def checked_json(path, data):
    if path.exists():
        if read(path) != data:
            raise ValueError("prior_preparation_binding_changed_" + str(path))
    else:
        write(path, data)


def camera_alias(camera, name):
    data = dict(camera, specification=dict(camera["specification"],name=name))
    expected = dict(data, specification=dict(data["specification"],name=camera["specification"]["name"]))
    if expected != camera:
        raise ValueError("numeric_camera_changed_while_aliasing")
    return data


def png_inventory(old, source_case):
    inventory = Counter()
    file_rows = []
    keys = []
    for tag, data, _ in chunks(old):
        inventory[tag.decode("ascii")] += 1
        if tag in TEXT:
            key, val = data.split(b"\0",1)
            keys.append(key.decode("latin1"))
            if key == b"File" and tag == b"tEXt":
                file_rows.append(source_case.encode("ascii") in val.lower())
    if file_rows != [True]:
        raise ValueError("archive_case_path_preflight_expected_one_File_tEXt")
    return dict(chunks=dict(sorted(inventory.items())),text_keys=keys,
        File_tEXt_contains_archive_condition_path=True)


def decoded(data):
    sys.path.insert(0,str(PIL_DIR))
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        if image.size != (640,640):
            raise ValueError("bound_fit_image_shape_changed")
        return image.convert("RGB").tobytes(),image.convert("RGBA").tobytes()


def remap_images(source, origin, destination, manifest):
    observations, rows = [], []
    paths = {}
    for old, alias in (("normal","reference"),("current","current")):
        for index,row in enumerate(source["images"][old],1):
            name = "view" + str(index)
            archived = bind_prior(row,manifest)
            original = archived.read_bytes()
            old_meta = png_inventory(original,origin)
            cleaned = neutral_png(original)
            rgb, rgba = decoded(original)
            next_rgb, next_rgba = decoded(cleaned)
            if rgb != next_rgb or rgba != next_rgba or len(rgb) != 640*640*3:
                raise ValueError("neutral_png_changed_pixels")
            sanitized = list(chunks(cleaned))
            if any(tag[0]&32 for tag, _, _ in sanitized):
                raise ValueError("neutral_png_ancillary_chunk_survived")
            if [encoded for tag,_,encoded in chunks(original) if not tag[0]&32] != [encoded for _,_,encoded in sanitized]:
                raise ValueError("neutral_png_changed_critical_chunks")
            role = alias+"_"+name
            dest = destination/"images"/(role+".png")
            checked_bytes(dest,cleaned)
            image = abs_id(dest)
            camera = camera_alias(row["camera"],name)
            rows.append(dict(image,path="images/"+dest.name,role=role,camera=camera,width=640,height=640,mimeType="image/png"))
            observations.append(dict(original=abs_id(archived),neutral=image,original_inventory=old_meta,
                neutral_chunks=sorted({tag.decode("ascii")for tag,_,_ in sanitized}),RGB_elements=len(rgb),
                RGBA_elements=len(rgba),RGB_SHA256=hashlib.sha256(rgb).hexdigest(),exact_whole_RGB=True,exact_whole_RGBA=True,
                numeric_camera_unchanged=True))
            paths[role]=dest
    if rows[0]["camera"] != rows[2]["camera"] or rows[1]["camera"] != rows[3]["camera"]:
        raise ValueError("prepared_numeric_cameras_do_not_match")
    return paths,rows,observations


def job_running(directory):
    command = ("Get-CimInstance Win32_Process -ErrorAction Stop | "
        "Where-Object Name -eq 'blender.exe' | Select-Object CommandLine | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",command],
        check=True,capture_output=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    if not result.stdout.strip():
        return False
    rows = json.loads(result.stdout)
    if isinstance(rows,dict):
        rows = [rows]
    return any(str(directory).casefold() in (row.get("CommandLine") or "").casefold()for row in rows)


def worker_step(label, gen):
    """Use a successful matching prior worker receipt or keep the failed attempt and start a fresh tag."""
    attempts=[]
    for attempt in range(100):
        suffix=str(attempt).zfill(2)
        name=label+"_"+suffix
        directory=HERE/"private/jobs"/name
        args=gen(suffix)
        job_file=directory/"job.json"
        run_file=directory/"run.json"
        if directory.exists():
            if not job_file.exists() or read(job_file)!=dict(args,receipt_path=str(directory/"receipt.json")):
                raise ValueError("prior_neutral_worker_binding_changed_"+name)
            if run_file.exists():
                result=read(run_file)
                receipt=Path(result["receipt_path"])
                if result["process"]["returncode"]==0 and receipt.exists() and result["receipt"]==read(receipt):
                    return args,result,True,attempts
            if job_running(directory):
                raise RuntimeError("prior_neutral_worker_still_running_"+name)
            attempts.append(dict(label=name,after_actual_process_query=True,prior=abs_id(run_file)if run_file.exists()else None,
                prior_output=abs_id(args["output_blend"])if "output_blend"in args and Path(args["output_blend"]).exists()else None))
        else:
            result=run_job("neutral_blend.py",args,name)
            return args,result,False,attempts
    raise RuntimeError("neutral_preparation_attempt_limit")


def source_bundle(alias, source_case, source, manifest, timings):
    folder=HERE/"private/prepared"/alias
    folder.mkdir(parents=True,exist_ok=True)
    with measure(timings,"bound_source_current_inputs"):
        init={key:bind_prior(desc,manifest)for key,desc in source["initial"].items()}
        with np.load(init["packet"],allow_pickle=False)as archive:
            if set(archive.files)!=ALLOWED_ARRAYS:
                raise ValueError("unexpected_numeric_packet_fields")
            arrays={key:archive[key]for key in archive.files}
        if any(array.dtype.kind not in "biuf" or not np.isfinite(array).all()for array in arrays.values()):
            raise ValueError("non_numeric_or_nonfinite_consumer_packet")
        if not np.array_equal(arrays["source_ids"],np.arange(len(arrays["vertices_local"]))) or not np.array_equal(arrays["protected_ids"],np.setdiff1d(arrays["source_ids"],arrays["I_ids"])):
            raise ValueError("invalid_actual_current_source_index_or_boundary")
        spec=read(init["spec"])
        if spec["ell"]!=source["ell"] or spec["max_operation_displacement_m"]!=source["ell"] or spec["max_cumulative_displacement_m"]!=source["ell"]:
            raise ValueError("fixed_budget_identity_mismatch")
        packed=io.BytesIO()
        np.savez_compressed(packed,**arrays)
        packet=folder/"input.npz"
        checked_bytes(packet,packed.getvalue())
    with measure(timings,"neutral_blend_resave"):
        args,job,reused,attempts=worker_step("neutral_"+alias+"_save",lambda tag:dict(mode="resave",object_name="surface",
            current_blend=str(init["blend"]),output_blend=str(folder/("v"+tag)/"before.blend")))
        if job["receipt"]["status"]!="saved_neutral" or not equal_identity(job["receipt"]["input_blend"],source["initial"]["blend"]):
            raise ValueError("neutral_saved_initial_source_receipt_mismatch")
        saved=Path(args["output_blend"])
        if job["receipt"]["output_blend"]!=abs_id(saved):
            raise ValueError("actual_neutral_saved_model_changed")
    with measure(timings,"sixteen_png_metadata_removal_and_exact_pixel_check"):
        images,rows,proof=remap_images(source,source_case,folder,manifest)
    return dict(folder=folder,initial=init,packet=packet,arrays=arrays,images=images,rows=rows,proof=proof,
                source=source,original_spec=spec,saved=saved,resave_job=job,resave_reused=reused,resave_attempts=attempts)


def create_cell(cell_id, bundle, timings):
    source=bundle["source"]
    arrays=bundle["arrays"]
    endpoint=HERE/"private/consumer_cases"/cell_id
    session=HERE/"private/sessions"/cell_id
    work=endpoint/"work"
    work.mkdir(parents=True,exist_ok=True)
    (session/"payloads").mkdir(parents=True,exist_ok=True)
    if any(work.iterdir()):
        raise ValueError("consumer_work_directory_not_empty")
    models=session/"before.blend"
    with measure(timings,"owned_cell_inputs"):
        checked_bytes(models,bundle["saved"].read_bytes())
        payload=endpoint/"input.npz"
        checked_bytes(payload,bundle["packet"].read_bytes())
        images=[]
        for row in bundle["rows"]:
            data=bundle["images"][row["role"]].read_bytes()
            dest=endpoint/row["path"]
            checked_bytes(dest,data)
            image=dict(row,**abs_id(dest))
            image["path"]=row["path"]
            images.append(image)
        views=[image["camera"]["specification"]for image in images[:2]]
    with measure(timings,"actual_neutral_cell_reopen_and_native_comparison"):
        args,job,reused,attempts=worker_step("neutral_"+cell_id+"_read",lambda tag:dict(mode="audit_read",object_name="surface",
            current_blend=str(models),expected_input_sha256=abs_id(models)["sha256"],base_npz=str(payload),
            readback_npz=str(session/("v"+tag)/"readback.npz"),scene_signature_json=str(session/("v"+tag)/"scene.json"),
            neutral_audit_path=str(session/("v"+tag)/"audit.json")))
        audit_file=Path(args["neutral_audit_path"])
        audit=read(audit_file)
        if audit["status"]!="verified_actual_reopen" or not audit["loaded_path_matches_requested_copy"] or audit["loaded_model"]!=abs_id(models):
            raise ValueError("fresh_neutral_cell_audit_unbound")
        with np.load(args["readback_npz"],allow_pickle=False)as actual:
            if set(actual.files)!=SAVED_ARRAYS or any(actual[k].dtype!=arrays[k].dtype or actual[k].shape!=arrays[k].shape
                    or actual[k].tobytes()!=arrays[k].tobytes()for k in actual.files):
                raise ValueError("fresh_neutral_cell_arrays_changed")
        scene=session/"scene.json"
        before_scene=read(bundle["initial"]["scene"])
        if read(Path(args["scene_signature_json"]))!=before_scene:
            raise ValueError("fresh_neutral_cell_scene_signature_changed")
        checked_bytes(scene,Path(args["scene_signature_json"]).read_bytes())
    with measure(timings,"neutral_task_state_and_scope"):
        spec_path=session/"spec.json"
        archived=bundle["original_spec"]
        spec=dict(archived,case_id=cell_id,source_original=str(models),base_blend_path=str(models),initial_npz=str(payload),
            baseline_scene=str(scene),render_views=views)
        checked_json(spec_path,spec)
        task=dict(task_id=cell_id,objective=OBJECTIVE,input_reference="input.npz",images=images,views=views,image_count=len(images),
            source_points=len(arrays["source_ids"]),triangles=len(arrays["faces"]),observation_points=len(arrays["F_source_ids"]),editable_points=len(arrays["I_ids"]),
            ell=source["ell"],units=dict(length="source_native",physical_scale="unlabelled",legacy_length_fields="Names with _m store source-native values."),
            max_operation_displacement_m=archived["max_operation_displacement_m"],max_cumulative_displacement_m=archived["max_cumulative_displacement_m"],
            region_scope="F_ids is the target patch. I_ids is its editable interior. Protected source IDs must remain unchanged.",
            numerical_image_access="A reference/current pair from each of two matched views. read_image_pixels(role) returns uint8 RGB using that role's frozen orthographic camera.",
            available_geometry="Current V and initial V0, source_ids, faces, F_ids, I_ids, protected_ids, n0 and the two camera projections.")
        task_path=endpoint/"task.json"
        checked_json(task_path,task)
        state=dict(case_id=cell_id,route="common",stage="paired",version=0,source_spec=str(spec_path),
            initial_npz=str(payload),current_npz=str(payload),current_scene=str(scene),
            current_blend=str(models),current_blend_identity=identity(models),operations=[],pending=None,next_readback_attempt=1)
        state_path=session/"session.json"
        checked_json(state_path,state)
        for path in (task_path,spec_path,scene,state_path):
            data=path.read_bytes().lower()
            if any(marker.encode("ascii") in data for marker in PRIVATE_MARKERS):
                raise ValueError("private_case_or_history_marker_in_cell_binding")
        files=[task_path,payload,spec_path,scene,models,audit_file]
        files.extend(endpoint/row["path"]for row in images)
    return dict(cell_id=cell_id,task=abs_id(task_path),before=abs_id(models),input=abs_id(payload),spec=abs_id(spec_path),
        initial_scene=abs_id(scene),session_path=str(session),work_path=str(work),initial_state=abs_id(state_path),audit=abs_id(audit_file),
        actual_read_receipt=abs_id(job["receipt_path"]),files=[abs_id(path)for path in files],read_job=job,read_reused=reused,read_attempts=attempts)


def main():
    wall,cpu=time.perf_counter(),time.process_time()
    timers={}
    plan=read("PLAN.json")
    if plan["cycle_id"]!=CYCLE or len(plan["sequence"])!=8:
        raise ValueError("frozen_eight_cell_plan_required")
    seq=plan["sequence"]
    if [row["cell_id"]for row in seq]!=["c"+str(i).zfill(2)for i in range(1,9)]:
        raise ValueError("expected_ordered_neutral_cell_ids")
    sequence_pairs=Counter(row["source_case"]for row in seq)
    if len(sequence_pairs)!=4 or set(sequence_pairs.values())!={2}:
        raise ValueError("four_pairs_required")
    manifest_bytes=(PRIOR/"MANIFEST.json").read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest()!=PRIOR_MANIFEST_SHA256:
        raise ValueError("fixed_prior_batch_inventory_changed")
    manifest={row["path"]:row for row in json.loads(manifest_bytes)["files"]}
    prior_seal=manifest_document("ALL_PROPOSALS_FREEZE.json",manifest)
    by_case={row["case_id"]:row for row in prior_seal["cases"]}
    if set(by_case)!=set(sequence_pairs):
        raise ValueError("frozen_prior_and_current_case_sets_differ")
    bundles={}
    prep_jobs=[]
    cells=[]
    case_map=[]
    for row in seq:
        cell,origin=(row[k]for k in ("cell_id","source_case"))
        if origin not in bundles:
            alias="s"+str(len(bundles)+1).zfill(2)
            source_name="private/cases/"+origin+"/INPUTS.json"
            source=manifest_document(source_name,manifest)
            bundles[origin]=source_bundle(alias,origin,source,manifest,timers)
            item=bundles[origin]
            prep_jobs.append(dict(kind="neutral_actual_save",source_alias=alias,job=item["resave_job"],
                reused=item["resave_reused"],attempts=item["resave_attempts"]))
        bundle=bundles[origin]
        entry=create_cell(cell,bundle,timers)
        prep_jobs.append(dict(kind="neutral_cell_fresh_read",cell_id=cell,job=entry.pop("read_job"),
            reused=entry.pop("read_reused"),attempts=entry.pop("read_attempts")))
        cells.append(entry)
        case_map.append(dict(cell_id=cell,source_case=origin,route=row["route"],source_input=manifest["private/cases/"+origin+"/INPUTS.json"],
            source_condition=by_case[origin]["condition"],evaluation_binding=by_case[origin]["evaluation_binding"],
            neutral_task=entry["task"],neutral_session=entry["session_path"],source_alias=bundle["folder"].name))
    pairs={}
    for origin in bundles:
        opposite=[x for x in case_map if x["source_case"]==origin]
        first,second=(next(x for x in cells if x["cell_id"]==entry["cell_id"])for entry in opposite)
        def normalized_task(entry):
            data=read(Path(entry["task"]["path"]))
            data.pop("task_id")
            return data
        if normalized_task(first)!=normalized_task(second) or not equal_identity(first["before"],second["before"]) or not equal_identity(first["input"],second["input"]):
            raise ValueError("paired_consumer_visible_binding_not_equivalent")
        pairs[bundles[origin]["folder"].name]=[first["cell_id"],second["cell_id"]]
    proof=[row for bundle in bundles.values()for row in bundle["proof"]]
    if len(proof)!=16 or not all(x["exact_whole_RGB"]and x["exact_whole_RGBA"]and x["original_inventory"]["File_tEXt_contains_archive_condition_path"]for x in proof):
        raise ValueError("sixteen_exact_neutral_fit_views_required")
    checked_json(HERE/"private/preparation/CASE_MAP.json",dict(cycle_id=CYCLE,cells=case_map,
        holdout_scope="Assessment descriptors copied from 009 all-case seal as opaque identity metadata. Their files were not opened."))
    checked_bytes(HERE/"private/isolation_fixtures/foreign_only.txt",b"ISOLATION_TEST_FOREIGN_SCOPE_DO_NOT_DELIVER\n")
    checked_json(HERE/"CONSUMER_INPUT_FREEZE.json",dict(cycle_id=CYCLE,status="pass",cells=cells,
        files=[item for row in cells for item in row["files"]],scope="Public numeric current data and sanitized fitting images only. Session state is mutable and excluded from files, but initial state identity retained."))
    write("INPUT_PREPARATION.json",dict(cycle_id=CYCLE,status="pass",neutral_cells=len(cells),actual_source_geometries=len(bundles),
        neutral_distinct_work_paths=len({c["work_path"]for c in cells}),paired_cells=pairs,
        original_File_tEXt_condition_paths_found=len(proof),PNG_files_sanitized=len(proof),exact_RGB_images=len(proof),exact_RGBA_images=len(proof),
        RGB_scalars_preserved=sum(row["RGB_elements"]for row in proof),
        fresh_disk_cell_reads=len(cells),neutral_case_audits_all_passed=True,actual_Bpy_launches=sum(not row["reused"]for row in prep_jobs),
        new_model_calls=0,holdout_or_private_target_bytes_opened=False,
        preparation_proof=identity(HERE/"private/preparation/IMAGE_AND_WORKER_PROOF.json")if (HERE/"private/preparation/IMAGE_AND_WORKER_PROOF.json").exists()else None,
        jobs=[dict(kind=row["kind"],label=row["job"]["label"],success=row["job"]["process"]["returncode"]==0,reused=row["reused"])for row in prep_jobs],
        timings=timers,wall_s=time.perf_counter()-wall,CPU_s=time.process_time()-cpu))
    write("private/preparation/IMAGE_AND_WORKER_PROOF.json",dict(cycle_id=CYCLE,images=proof,jobs=prep_jobs,
        source_bundle_packet_fields=sorted(ALLOWED_ARRAYS),
        scope="Full original PNG paths and actual engine receipts are private. Geometry and render inputs are stripped before consumer delivery."))
    result=read("INPUT_PREPARATION.json")
    result["preparation_proof"]=abs_id(HERE/"private/preparation/IMAGE_AND_WORKER_PROOF.json")
    write("INPUT_PREPARATION.json",result)
    print(json.dumps({key:result[key]for key in ("status","neutral_cells","PNG_files_sanitized","exact_RGB_images","actual_Bpy_launches","wall_s")},ensure_ascii=False))


if __name__=="__main__":
    main()
