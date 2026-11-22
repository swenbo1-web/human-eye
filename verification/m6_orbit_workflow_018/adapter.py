"""Case adapter for shared native workflow and one optional geometric preview."""
from pathlib import Path
import shutil

from native import PRIVATE, SOURCE_SHA, arrays, artifact, equal, np, read, render_views, save_arrays, worker, write

SHARED = PRIVATE/"shared"
NATIVE_KEYS=("source_ids","matrix_world","poly_offsets","poly_vertices","polygon_materials",
             "loop_vertex_indices","attr_custom_normal","attr_sharp_edge")


def load_state(session):
    return read(Path(session)/"state.json")


def save_state(session,state):
    write(session/"state.json",state,replace=True)


def case_source(session):
    session=Path(session).resolve(strict=True)
    if not session.is_relative_to(PRIVATE):
        raise ValueError("session_outside_owned_bundle")
    return session,read(session/"task.json"),load_state(session)


def within(path,root):
    path=Path(path).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("session_owned_file_required")
    return path


def readback(session,directory, model):
    bundle=read(SHARED/"BUNDLE.json")
    return worker("read",model,directory,object_name=bundle["object_name"],
                   output_npz=str(directory/"mesh.npz"),scene=str(directory/"scene.json"))


def prepare_session(case,session):
    case,session=Path(case).resolve(),Path(session).resolve()
    if not (case.is_relative_to(PRIVATE) and session.is_relative_to(PRIVATE)):
        raise ValueError("owned_consumer_or_preflight_session_required")
    session.mkdir(parents=True,exist_ok=False)
    for name in ("task.json","input.npz"):
        source=case/name
        if artifact(source)["sha256"]!=artifact(SHARED/name)["sha256"]:
            raise ValueError("different_public_seed")
        shutil.copyfile(source,session/name)
    shutil.copyfile(SHARED/"model.blend",session/"model.blend")
    if artifact(session/"model.blend")["sha256"]!=SOURCE_SHA:
        raise ValueError("initial_neutral_blend_mismatch")
    proof=readback(session,session/"read_initial",session/"model.blend")
    frozen=arrays(session/"input.npz")
    independent=arrays(proof["readback"]["path"])
    if any(not equal(independent[key],frozen[key]) for key in ("source_ids","vertices_world","matrix_world","faces")):
        raise ValueError("session_initial_independent_readback_mismatch")
    state=dict(version=0,initial_npz=str(session/"input.npz"),current_npz=str(session/"input.npz"),
        current_blend=str(session/"model.blend"),initial_blend=str(session/"model.blend"),
        initial_read=proof,current_read=proof,operations=[],pending=None)
    write(session/"state.json",state)
    return state


def inspect(session,args):
    session, task, state=case_source(session)
    g=arrays(within(state["current_npz"],session))
    requested=args.get("source_ids")
    if requested is not None:
        ids=np.asarray(requested)
        if ids.ndim!=1 or not np.issubdtype(ids.dtype,np.integer) or len(ids)>80 or not np.isin(ids,g["source_ids"]).all():
            raise ValueError("bounded_public_source_IDs_required")
        return dict(public=dict(version=state["version"],source_ids=ids.tolist(),
            vertices_world=g["vertices_world"][ids].tolist(),editable=np.isin(ids,g["I_ids"]).tolist()))
    return dict(public=dict(version=state["version"],geometry=dict(vertices=len(g["source_ids"]),triangles=len(g["faces"]),
         editable=len(g["I_ids"]),observed=len(g["F_source_ids"])),public_intent=task["public_intent"],
         last_commit=state["operations"][-1]["public"] if state["operations"] else None))


def displacement_receipt(session, task, state, payload):
    path=within(payload,session)
    packet=arrays(within(state["current_npz"],session))
    data=arrays(path)
    ids=data["source_ids"]
    if ids.ndim!=1 or not np.issubdtype(ids.dtype,np.integer) or len(ids)<1 or len(np.unique(ids))!=len(ids):
        raise ValueError("invalid_sparse_source_IDs")
    if not np.isin(ids, packet["I_ids"]).all():
        raise ValueError("outside_fixed_right_orbit_editable_domain")
    keys=[key for key in ("positions_world","displacements_world") if key in data]
    if len(keys)!=1:
        raise ValueError("one_payload_mode_required")
    values=data[keys[0]]
    if values.shape!=(len(ids),3) or not np.isfinite(values).all():
        raise ValueError("finite_coordinates_for_submitted_IDs_required")
    initial=arrays(within(state["initial_npz"],session))
    before=packet["vertices_world"][ids]
    requested=values if keys[0]=="positions_world" else before+values
    motion=requested-before
    intent=task["public_intent"]
    tolerance=4e-14
    if (np.linalg.norm(motion,axis=1).max()>intent["max_operation_displacement"]+tolerance or
            np.linalg.norm(requested-initial["vertices_world"][ids],axis=1).max()>
            intent["max_cumulative_displacement"]+tolerance):
        raise ValueError("submitted_vertices_exceed_registered_motion_cap")
    return path,packet,initial,ids,requested,np.any(motion!=0.,axis=1)


def native_write(session, task, state, payload, output, tag):
    source,packet,initial,ids,requested,active=displacement_receipt(session,task,state,payload)
    model=output/"model.blend"
    bundle=read(SHARED/"BUNDLE.json")
    receipt=worker("write",within(state["current_blend"],session),output,object_name=bundle["object_name"],
        operation_id=tag,output_blend=str(model),edit_payload=str(source),
        allowed_ids_path=str(session/"input.npz"))
    if (receipt["output_blend"]!=artifact(model)
            or receipt["submitted_payload"]!=artifact(source) or not receipt["native_outside_submitted_bitwise"]):
        raise ValueError("sparse_writer_receipt_mismatch")
    return model,packet,initial,ids,requested,active


def native_technical(original_receipt, proof, initial, before, ids, requested, active, budget, tol):
    output=arrays(proof["readback"]["path"])
    original=arrays(original_receipt["readback"]["path"])
    scene_before=read(original_receipt["scene"]["path"])
    scene_after=read(proof["scene"]["path"])
    expected=before["vertices_local"].copy()
    affine=np.linalg.inv(before["matrix_world"])
    expected[ids[active]]=(requested[active]@affine[:3,:3].T+affine[:3,3]).astype(np.float32)
    outside=initial["protected_ids"]
    moved=np.linalg.norm(output["vertices_world"]-initial["vertices_world"],axis=1)
    checks=dict(native_requested_roundtrip=equal(output["vertices_local"],expected),
        native_topology_source_identity_and_custom_attributes=all(equal(original[key],output[key]) for key in NATIVE_KEYS),
        all_protected_vertices_native_bitwise=equal(output["vertices_local"][outside],initial["vertices_local"][outside]),
        current_displacement_cap=float(moved.max())<=budget+tol,
        materials_UVs_textures_and_scene_equal=scene_before["signature_sha256"]==scene_after["signature_sha256"],
        custom_normals_preserved=scene_before["normals"]==scene_after["normals"],
        custom_storage_verified=scene_after["normals"]["has_custom_normals"] and "attr_custom_normal" in output)
    return dict(status="pass" if all(checks.values()) else "failed",checks=checks,
                changed_points=int(np.count_nonzero(moved)),outside_changed_points=int(np.count_nonzero(moved[outside])),
                maximum_displacement=float(moved.max()),derived_triangles_unchanged=equal(original["faces"],output["faces"])),output


def preview(session,args):
    session,task,state=case_source(session)
    output=Path(args["output_dir"]).resolve()
    if not output.is_relative_to(session) or state["version"]!=args["expected_version"]:
        raise ValueError("wrong_preview_version_or_directory")
    model=within(state["current_blend"],session)
    if args["payload_path"] is not None:
        if artifact(within(args["payload_path"],session))["sha256"]!=args["payload_sha256"]:
            raise ValueError("preview_payload_identity_changed")
        model,*_=native_write(session,task,state,args["payload_path"],output/"draft","preview")
    views=read(SHARED/"BUNDLE.json")["views"]
    frames=render_views(model,output/"render",[v for v in views if v["name"] in ("front","angled")])
    return dict(images=frames,public=dict(version=state["version"],speculative=args["payload_path"] is not None,
        images_bound_to_actual_blender=True),private=dict(model=artifact(model)))


def submit_edit(session,payload_path,expected_version,operation_id):
    session,task,state=case_source(session)
    if expected_version!=state["version"]:
        raise ValueError("wrong_current_geometry_version")
    version=state["version"]+1
    home=session/"states"/f"v{version:02}"
    model,before,initial,ids,requested,active=native_write(session,task,state,payload_path,home/"write",operation_id)
    proof=readback(session,home/"reopen",model)
    budget=task["public_intent"]
    technical,output=native_technical(state["initial_read"],proof,initial,before,ids,requested,active,
        budget["max_cumulative_displacement"],budget["world_preservation_tolerance"])
    status="saved_and_independently_read" if technical["status"]=="pass" else "technical_failed_retained"
    public=dict(version=version,status=status,independently_reopened=True,technical=technical)
    if technical["status"]!="pass":
        write(home/"FAILED.json",dict(public,proof=proof))
        return public
    numeric=dict(before)
    numeric.update(vertices=output["vertices_world"],vertices_world=output["vertices_world"],vertices_local=output["vertices_local"])
    current=home/"geometry.npz"
    save_arrays(current,**numeric)
    record=dict(operation_id=operation_id,payload=artifact(payload_path),public=public)
    state.update(version=version,current_blend=str(model),current_npz=str(current),current_read=proof,
                 operations=[*state["operations"],record])
    save_state(session,state)
    return dict(public,saved_model=str(model),actual_independent_read=proof)


def save_readback(session):
    session,_,state=case_source(session)
    source=within(state["current_blend"],session)
    target=session/"final_read"/f"v{state['version']:02}"
    if target.exists():
        proof=read(target/"receipt.json")
        if proof["initial"]!=artifact(source):
            raise ValueError("saved_file_changed_after_independent_readback")
    else:
        proof=readback(session,target,source)
    expected=arrays(within(state["current_npz"],session))
    data=arrays(proof["readback"]["path"])
    actual_match=all(equal(expected[k],data[k]) for k in ("vertices_world","vertices_local","source_ids","matrix_world"))
    technical=state["operations"][-1]["public"]["technical"] if state["operations"] else None
    result=dict(version=state["version"],status="confirmed_saved" if state["operations"] and actual_match
        else "initial_only" if actual_match else "readback_mismatch",independently_reopened=actual_match,
        technical=technical,saved_model=str(source),readback=proof)
    note=target/"FINISH.json"
    if not note.exists():
        write(note,result)
    return result


def m6_preview(session,args):
    from orbit_preview import solve_preview
    session,task,state=case_source(session)
    p=arrays(within(state["current_npz"],session))
    if state["version"]!=args["expected_version"]:
        raise ValueError("preview_requires_current_version")
    saved=within(state["initial_npz"],session)
    initial=arrays(saved)
    maximum=task["public_intent"]["max_cumulative_displacement"]
    used=float(np.max(np.linalg.norm(p["vertices_world"]-initial["vertices_world"],axis=1)))
    root=session/"m6"/f"v{state['version']:02}"
    root.mkdir(parents=True,exist_ok=False)
    keys=("skin_source_ids","reference_face_ids","mirror_plane_origin","mirror_plane_normal","front_direction","fixed_source_ids")
    answer=solve_preview(p["vertices_world"],p["faces"],p["source_ids"],target_source_ids=p["I_ids"],
                        max_displacement=maximum-used,**{k:p[k] for k in keys})
    raw=dict(answer)
    if "candidate_vertices_world" in raw:
        del raw["candidate_vertices_world"]
    serial=lambda item: item.tolist() if hasattr(item,"tolist") else item
    import json
    raw=json.loads(json.dumps(raw,default=serial,allow_nan=False))
    record=write(root/"solve.json",raw)
    if answer["status"]!="candidate":
        return dict(payload_path=None,observed_version=state["version"],facts=dict(status="failed",
            failure_reasons=answer["failure_reasons"]),private=record)
    field=np.asarray(answer["displacements_world"],dtype=np.float64)
    ids=np.asarray(answer["source_ids"],dtype=np.int64)
    stored=save_arrays(root/"field.npz",source_ids=ids,displacements_world=field)
    changed=ids[np.any(field!=0,axis=1)]
    bbox=p["vertices_world"][changed]
    return dict(payload_path=stored["path"],observed_version=state["version"],
        facts=dict(status="preview_available",changed_points=len(changed),outside_editable_points_changed=0,
            changed_world_bbox=[bbox.min(axis=0).tolist(),bbox.max(axis=0).tolist()],
            maximum_displacement=float(np.linalg.norm(field,axis=1).max())),private=record)
