"""Native identity and weight extraction helpers for the isolated 021 worker."""
from pathlib import Path
import hashlib
import json

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"


def artifact(path):
    path=Path(path).resolve(strict=True); raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def check(ref):
    actual=artifact(ref["path"])
    if any(actual[k]!=ref[k] for k in ("path","bytes","sha256")):
        raise ValueError("bound_file_identity_changed_"+Path(ref["path"]).name)
    return Path(actual["path"])


def owned(path,require_new=False):
    path=Path(path).resolve()
    if not path.is_relative_to(PRIVATE.resolve()): raise ValueError("021_output_outside_owned_private")
    if require_new and path.exists(): raise FileExistsError("retain_existing_021_artifact_"+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    return path


def write(path,value):
    path=owned(path,True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False); stream.write("\n")
    return artifact(path)


def save(path,**arrays):
    path=owned(path,True)
    with path.open("xb") as stream: np.savez_compressed(stream,**arrays)
    return artifact(path)


def exact(a,b): return a.dtype==b.dtype and a.shape==b.shape and a.tobytes()==b.tobytes()


def digest(values):
    values=np.asarray(values)
    return dict(shape=list(values.shape),dtype=str(values.dtype),sha256=hashlib.sha256(values.tobytes()).hexdigest())


def json_value(value):
    if value is None or isinstance(value,(str,int,float,bool)): return value
    if isinstance(value,set): return sorted(value)
    if isinstance(value,bpy.types.ID): return dict(ID_name=value.name,ID_type=value.bl_rna.identifier)
    if hasattr(value,"name") and hasattr(value,"bl_rna"):
        return dict(RNA_name=value.name,RNA_type=value.bl_rna.identifier)
    if hasattr(value,"to_dict"): return json_value(value.to_dict())
    if isinstance(value,dict): return {str(k):json_value(v) for k,v in value.items()}
    try: return [json_value(v) for v in value]
    except TypeError: return str(type(value).__name__)


def rna_settings(value):
    result={}
    runtime={"rna_type","id_data","session_uid","users","is_evaluated","is_runtime_data","original",
        "is_updated","is_updated_data","is_updated_transform","execution_time","is_valid"}
    for prop in value.bl_rna.properties:
        name=prop.identifier
        if name in runtime or prop.type=="COLLECTION": continue
        try: result[name]=json_value(getattr(value,name))
        except (AttributeError,RuntimeError,TypeError): continue
    return result


def animation(value):
    data=value.animation_data
    if data is None: return None
    return dict(action=data.action.name if data.action else None,
        drivers=[dict(path=f.data_path,index=f.array_index,mute=f.mute,expression=f.driver.expression)
                 for f in data.drivers],
        nla=[dict(name=track.name,mute=track.mute,is_solo=track.is_solo,
            strips=[dict(name=s.name,action=s.action.name if s.action else None,
                frame_start=s.frame_start,frame_end=s.frame_end,mute=s.mute,influence=s.influence) for s in track.strips])
            for track in data.nla_tracks])


def mesh_arrays(obj,arm):
    mesh=obj.data; mesh.calc_loop_triangles(); names=[b.name for b in arm.data.bones]
    indices={name:i for i,name in enumerate(names)}
    native=np.asarray([tuple(v.co) for v in mesh.vertices],dtype=np.float32)
    matrix=np.asarray([tuple(row) for row in obj.matrix_world],dtype=np.float64)
    local=native.astype(np.float64)
    world=(np.column_stack((local,np.ones(len(local))))@matrix.T)[:,:3]
    offsets=[0]; polygon_vertices=[]
    for polygon in mesh.polygons:
        polygon_vertices.extend(polygon.vertices); offsets.append(len(polygon_vertices))
    weights=np.zeros((len(native),len(names)),dtype=np.float64); unknown=[]
    for vertex in mesh.vertices:
        for group in vertex.groups:
            name=obj.vertex_groups[group.group].name
            if name in indices: weights[vertex.index,indices[name]]=group.weight
            else: unknown.append((vertex.index,group.group,float(group.weight)))
    arrays=dict(vertices=local,vertices_local=native,vertices_world=world,
        source_ids=np.arange(len(native),dtype=np.int64),matrix_world=matrix,
        armature_matrix_world=np.asarray([tuple(row) for row in arm.matrix_world],dtype=np.float64),
        faces=np.asarray([tuple(t.vertices) for t in mesh.loop_triangles],dtype=np.int64),
        triangle_polygon_ids=np.asarray([t.polygon_index for t in mesh.loop_triangles],dtype=np.int64),
        poly_offsets=np.asarray(offsets,dtype=np.int64),poly_vertices=np.asarray(polygon_vertices,dtype=np.int64),
        edges=np.asarray([tuple(e.vertices) for e in mesh.edges],dtype=np.int64),
        weights=weights,weights_float32=weights.astype(np.float32),names=np.asarray(names),
        vertex_group_names=np.asarray([g.name for g in obj.vertex_groups]),
        bone_rest=np.asarray([[tuple(row) for row in bone.matrix_local] for bone in arm.data.bones],dtype=np.float32),
        bone_pose_basis=np.asarray([[tuple(row) for row in bone.matrix_basis] for bone in arm.pose.bones],dtype=np.float32),
        corner_normals=np.asarray([tuple(n.vector) for n in mesh.corner_normals],dtype=np.float32),
        polygon_materials=np.asarray([p.material_index for p in mesh.polygons],dtype=np.int32),
        loop_vertex_indices=np.asarray([loop.vertex_index for loop in mesh.loops],dtype=np.int64),
        invalid_group_influences=np.asarray(unknown,dtype=np.float64).reshape(-1,3),
        polygon_smooth=np.asarray([p.use_smooth for p in mesh.polygons],dtype=bool))
    extra={"UV_layers":[],"attributes":[]}
    for i,layer in enumerate(mesh.uv_layers):
        key="uv_%03d"%i; arrays[key]=np.asarray([tuple(v.uv) for v in layer.data],dtype=np.float32)
        extra["UV_layers"].append(dict(name=layer.name,key=key,active_render=layer.active_render))
    for i,attr in enumerate(mesh.attributes):
        key="attribute_%03d"%i; field=None
        if len(attr.data):
            field=next((name for name in ("vector","value","color") if hasattr(attr.data[0],name)),None)
        row=dict(name=attr.name,domain=attr.domain,data_type=attr.data_type,count=len(attr.data),key=key if field else None)
        if field:
            values=[getattr(item,field) for item in attr.data]
            arrays[key]=np.asarray([tuple(v) if not isinstance(v,(int,float,bool)) else v for v in values])
        extra["attributes"].append(row)
    return arrays,extra


def nonweight_identity(obj,arm,arrays,extra):
    # The reused scene signature includes all materials/packed image identities,
    # native UVs and other objects. Only the edited target's weights are omitted.
    import sys
    sys.path.insert(0,str(HERE.parent/"m6_local_reference_016"))
    import blender_common as core
    raw=core.scene_signature(obj)
    scene={k:raw[k] for k in ("objects","materials","images","scenes","libraries")}
    for row in scene["objects"]:
        if row["name"]==obj.name: row["mesh"].pop("vertex_weights_hash",None)
    exclude={"weights","weights_float32"}
    body=dict(scene=scene,arrays={k:digest(v) for k,v in arrays.items() if k not in exclude},extra=extra,
        target=dict(name=obj.name,data_name=obj.data.name,parent=obj.parent.name if obj.parent else None,
            matrix_parent_inverse=[list(r) for r in obj.matrix_parent_inverse],
            matrix_basis=[list(r) for r in obj.matrix_basis],
            vertex_groups=[dict(index=g.index,name=g.name,lock_weight=g.lock_weight) for g in obj.vertex_groups],
            modifiers=[rna_settings(m) for m in obj.modifiers],constraints=[rna_settings(c) for c in obj.constraints],animation=animation(obj),
            custom_properties=json_value(dict(obj.items()))),
        armature=dict(name=arm.name,data_name=arm.data.name,settings=rna_settings(arm.data),
            bones=[rna_settings(b) for b in arm.data.bones],
            pose_bones=[dict(name=b.name,rotation_mode=b.rotation_mode,
                constraints=[rna_settings(c) for c in b.constraints],custom_properties=json_value(dict(b.items()))) for b in arm.pose.bones],
            modifiers=[rna_settings(m) for m in arm.modifiers],constraints=[rna_settings(c) for c in arm.constraints],animation=animation(arm),
            custom_properties=json_value(dict(arm.items()))))
    encoded=json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf8")
    return dict(sha256=hashlib.sha256(encoded).hexdigest(),record=body,
        scope="Full saved non-weight scene/rig/rest identity; target bone-group weights alone excluded; invalid/nonbone influences retained.")


def load_archives(job):
    result={}
    for key in ("binding_data","shoulder_baseline","candidate_data"):
        path=check(job["archives"][key])
        with np.load(path,allow_pickle=False) as z: result[key]={name:z[name] for name in z.files}
    return result


def archive_checks(arrays,archives):
    b,s,c=(archives[k] for k in ("binding_data","shoulder_baseline","candidate_data"))
    names=arrays["names"].tolist()
    checks=dict(vertex_count=len(arrays["source_ids"])==28318,bone_count=len(names)==88,
        native_polygon_count=len(arrays["poly_offsets"])-1==29320,
        binding_bone_order=names==b["names"].tolist(),shoulder_bone_order=names==s["names"].tolist(),
        binding_rest_native_exact=exact(arrays["vertices_local"],b["rest"].astype(np.float32)),
        shoulder_rest_native_exact=exact(arrays["vertices_local"],s["verts"].astype(np.float32)),
        candidate_rest_native_exact=exact(arrays["vertices_local"],c["rest"].astype(np.float32)),
        original_actual_triangle_order=exact(arrays["faces"],s["tris"].astype(np.int64)),
        original_edge_order=exact(arrays["edges"],s["edges"].astype(np.int64)),
        bone_rest_matrices_exact=exact(arrays["bone_rest"],s["bone_rest"].astype(np.float32)))
    return dict(checks=checks,pass_all=all(checks.values()),
        native_vertex_group_order_equals_bone_order=arrays["vertex_group_names"].tolist()==names,
        native_weights_vs_historical_baseline_exact=exact(arrays["weights_float32"],s["weights"].astype(np.float32)),
        original_weights_vs_native_max_abs=float(np.abs(arrays["weights"]-b["weights"]).max()),
        historical_archive_vs_candidate_max_abs=float(np.abs(s["weights"]-c["weights"]).max()),
        native_corner_normals_vs_archive_max_abs=float(np.abs(arrays["corner_normals"].astype(np.float64)-s["normals"]).max()),
        source_index_evidence="Original row mapping established by three archived rest arrays, ordered native triangles/edges, and named bone-rest matrices; no nearest-coordinate matching.")


def requested_weights(descriptor,names):
    path=check(descriptor)
    loaded=np.load(path,allow_pickle=False)
    if isinstance(loaded,np.ndarray): weights=loaded
    else:
        with loaded as z:
            weights=z[descriptor.get("key","weights")]
            if "names" in z.files and z["names"].tolist()!=list(names): raise ValueError("requested_weight_bone_order_changed")
    weights=np.asarray(weights,dtype=np.float64)
    if weights.shape!=(28318,88) or not np.isfinite(weights).all() or (weights<0).any() or (weights>1).any():
        raise ValueError("finite_28318_by_88_unit_interval_weights_required")
    if float(np.abs(weights.sum(axis=1)-1).max())>1e-5: raise ValueError("requested_weights_not_normalized")
    return weights
