"""Bind full native connectivity and render two RAM-only geometry layers."""

from pathlib import Path
import hashlib
import importlib.util
import json
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OUTPUT=HERE/"private/render"
PRIOR=ROOT/"m6_local_reference_016"
sys.path.insert(0,str(PRIOR))
from common import PYTHON,BLENDER
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np

SOURCE_SHA="92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
LAYERS={"main":(4598,),"thin_union":(5221,27638)}


def artifact(path):
    path=Path(path).resolve(strict=True); data=path.read_bytes()
    return dict(path=str(path),bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def read(path): return json.loads(Path(path).read_bytes())


def check(ref):
    if artifact(ref["path"])!=ref: raise ValueError("bound_identity_changed_"+Path(ref["path"]).name)
    return Path(ref["path"])


def fresh(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False); stream.write("\n")
    return artifact(path)


def arrays(path):
    with np.load(path,allow_pickle=False) as packet: return {key:packet[key] for key in packet.files}


def save_arrays(path,**values):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as stream: np.savez_compressed(stream,**values)
    return artifact(path)


def connectivity(packet):
    ids=packet["source_ids"]; faces=packet["faces"]
    if len(ids)!=28318 or not np.array_equal(ids,np.arange(len(ids))):
        raise ValueError("registered_full_native_source_mapping_changed")
    parent=np.arange(len(ids))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]; i=int(parent[i])
        return i
    for a,b,c in faces:
        roots=sorted({find(int(a)),find(int(b)),find(int(c))})
        for root in roots[1:]: parent[root]=roots[0]
    labels=np.asarray([find(i) for i in range(len(ids))],dtype=np.int64)
    unique,counts=np.unique(labels,return_counts=True)
    groups=[]
    for label in (4598,5221,27638):
        if int(labels[label])!=label: raise ValueError("contract_native_component_label_not_confirmed_"+str(label))
        vertices=np.flatnonzero(labels==label)
        triangles=np.flatnonzero(np.isin(faces,vertices).all(axis=1))
        polygons=np.unique(packet["triangle_polygon_ids"][triangles])
        groups.append(dict(component_id=label,vertex_count=len(vertices),triangle_count=len(triangles),
            native_polygon_count=len(polygons),minimum_source_id=int(vertices.min()),
            world_minimum=packet["vertices_world"][vertices].min(axis=0).tolist(),
            world_maximum=packet["vertices_world"][vertices].max(axis=0).tolist()))
    return labels,dict(method="union all three edges of every full original loop triangle; component label=min native source ID",
        full_source_points=len(ids),full_loop_triangles=len(faces),full_native_polygons=len(packet["poly_offsets"])-1,
        total_components=len(unique),components=[dict(component_id=int(k),vertices=int(n)) for k,n in zip(unique,counts)],
        retained_groups=groups)


def main():
    started,cpu=time.perf_counter(),time.process_time()
    if (OUTPUT/"RENDER_LAYERS.json").exists():
        old=read(OUTPUT/"RENDER_LAYERS.json")
        for row in old["images"]: check(row["image"])
        print(json.dumps(dict(status="existing_verified",descriptor=str(OUTPUT/"RENDER_LAYERS.json")))); return
    OUTPUT.mkdir(parents=True,exist_ok=True)
    recovering=(OUTPUT/"JOB.json").exists() and not (OUTPUT/"WORKER_RECEIPT.json").exists()
    if recovering:
        return recover_publication(started,cpu)
    bound_ref=artifact(ROOT/"m6_orbit_signed_geometry_019/private/BOUND.json")
    bound=read(check(bound_ref))
    blend=bound["prior_initial_model"]; packet_ref=bound["packet"]
    if blend["sha256"]!=SOURCE_SHA or bound["source"]["sha256"]!=SOURCE_SHA: raise ValueError("wrong_v22")
    check(blend); check(bound["source"])
    packet=arrays(check(packet_ref))
    labels,components=connectivity(packet)
    component_ref=fresh(OUTPUT/"COMPONENTS.json",dict(components,packet=packet_ref,binding=bound_ref))
    mapping_specs=[]
    for layer,selected in LAYERS.items():
        keep=np.isin(labels,selected)
        rows=np.flatnonzero(keep[packet["faces"]].all(axis=1))
        native_vertices=np.unique(packet["faces"][rows]); remap=np.full(len(labels),-1,dtype=np.int64)
        remap[native_vertices]=np.arange(len(native_vertices))
        polygons=np.unique(packet["triangle_polygon_ids"][rows]); polygon_offsets=[0]; polygon_vertices=[]
        for polygon in polygons:
            start,stop=packet["poly_offsets"][polygon:polygon+2]
            polygon_vertices.extend(packet["source_ids"][packet["poly_vertices"][start:stop]].tolist())
            polygon_offsets.append(len(polygon_vertices))
        path=OUTPUT/"inputs"/(layer+"_mapping.npz")
        mapping=save_arrays(path,component_ids=np.asarray(selected,dtype=np.int64),
            display_vertex_native_rows=native_vertices,display_vertex_source_ids=packet["source_ids"][native_vertices],
            display_vertices_local=packet["vertices_local"][native_vertices],matrix_world=packet["matrix_world"],
            display_triangle_original_rows=rows,display_triangle_native_polygon_ids=packet["triangle_polygon_ids"][rows],
            display_triangle_source_vertex_ids=packet["source_ids"][packet["faces"][rows]],
            display_triangle_vertex_indices=remap[packet["faces"][rows]],
            native_polygon_ids=polygons,native_polygon_offsets=np.asarray(polygon_offsets,dtype=np.int64),
            native_polygon_source_vertex_ids=np.asarray(polygon_vertices,dtype=np.int64))
        mapping_specs.append(dict(layer=layer,mapping=mapping))
    views=[row for row in bound["before"] if row["role"] in ("front","angled")]
    if [row["role"] for row in views]!=["front","angled"]: raise ValueError("fixed_two_views_missing")
    for row in views: check(row["image"])
    job=dict(current_blend=blend,packet=packet_ref,object_name=bound["object_name"],views=views,layers=mapping_specs,
        output_root=str(OUTPUT),receipt_path=str(OUTPUT/"WORKER_RECEIPT.json"),
        style=dict(single_color=[.68,.64,.58],world_color=[.10,.10,.11],light="STUDIO",show_shadows=True,show_cavity=True))
    job_ref=fresh(OUTPUT/"JOB.json",job)
    worker=artifact(HERE/"blender_layers.py")
    monitor_source=ROOT/"m6_shape_train_001/process_runner.py"
    module=importlib.util.spec_from_file_location("layer_020_process_monitor",monitor_source)
    monitor=importlib.util.module_from_spec(module); module.loader.exec_module(monitor); monitor.HERE=OUTPUT
    command=[str(BLENDER),"--factory-startup","--disable-autoexec","--background","--threads","1",blend["path"],
        "--python-exit-code","23","--python",worker["path"],"--","--job",job_ref["path"]]
    process=monitor.run(command,"layers_001",timeout_s=240,rss_limit_bytes=4*1024**3)
    if process["returncode"]!=0: raise RuntimeError("layer_render_failed_preserve_process_attempt")
    receipt=read(OUTPUT/"WORKER_RECEIPT.json")
    check(blend); check(bound["source"]); check(packet_ref)
    image_rows=[]
    for row in receipt["images"]:
        raw=check(row["image"]).read_bytes(); cleaned=neutral_png(raw)
        pixels=read_png_rgb(raw); other=read_png_rgb(cleaned)
        if pixels.shape!=(720,720,3) or not np.array_equal(pixels,other) or np.ptp(pixels)==0:
            raise ValueError("rendered_frame_or_metadata_filter_invalid")
        target=OUTPUT/"images"/row["layer"]/(row["role"]+".png")
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("xb") as stream: stream.write(cleaned)
        image_rows.append(dict(row,raw_render=row["image"],image=artifact(target),
            RGB_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),samples=int(pixels.size)))
    result=dict(status="four_layer_frames_rendered",cycle_id="M6-ORBIT-LAYER-WITNESS-020",
        source_binding=bound_ref,initial_model=blend,original_model=bound["source"],packet=packet_ref,
        components=component_ref,mappings=receipt["mappings"],images=image_rows,original_appearance=views,
        worker=worker,job=job_ref,worker_receipt=artifact(OUTPUT/"WORKER_RECEIPT.json"),
        process=process,process_monitor=artifact(monitor_source),new_Blender_processes=1,rendered_frames=4,
        geometry_saves=0,scene_changes_only_in_RAM=True,style=job["style"],
        original_transparency_evaluated=False,
        transparency_scope="Retained geometry rendered opaque in common neutral color; original bound complete appearance remains separate.",
        no_A_B_ray_depths_computed=True,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    fresh(OUTPUT/"RENDER_LAYERS.json",result)
    print(json.dumps(dict(status=result["status"],descriptor=str(OUTPUT/"RENDER_LAYERS.json"),
        images=[row["image"]["path"] for row in image_rows],wall_s=result["wall_s"])))


def recover_publication(started,cpu):
    old_job=read(OUTPUT/"JOB.json")
    prior_process=read(OUTPUT/"private/processes/layers_001.json")
    if prior_process["returncode"]!=23 or prior_process["status"]!="failed":
        raise ValueError("not_the_known_completed_render_receipt_failure")
    stderr=(OUTPUT/"private/processes/layers_001.stderr.log").read_text(encoding="utf8")
    if "output_outside_refine_batch" not in stderr: raise ValueError("recovery_failure_cause_changed")
    stdout=(OUTPUT/"private/processes/layers_001.stdout.log").read_text(encoding="utf8")
    if stdout.count("render           | Saved:")!=4: raise ValueError("first_attempt_did_not_write_exactly_four_frames")
    for layer in ("main","thin_union"):
        for role in ("front","angled"):
            path=OUTPUT/"raw"/layer/(role+".png")
            pixels=read_png_rgb(path.read_bytes())
            if pixels.shape!=(720,720,3) or np.ptp(pixels)==0: raise ValueError("existing_render_invalid")
    for key in ("current_blend","packet"): check(old_job[key])
    job_ref=fresh(OUTPUT/"RECOVERY_JOB.json",dict(old_job,recover_existing_frames=True))
    monitor_source=ROOT/"m6_shape_train_001/process_runner.py"
    spec=importlib.util.spec_from_file_location("layer_020_recovery_monitor",monitor_source)
    monitor=importlib.util.module_from_spec(spec); spec.loader.exec_module(monitor); monitor.HERE=OUTPUT
    worker=artifact(HERE/"blender_layers.py")
    command=[str(BLENDER),"--factory-startup","--disable-autoexec","--background","--threads","1",old_job["current_blend"]["path"],
             "--python-exit-code","23","--python",worker["path"],"--","--job",job_ref["path"]]
    process=monitor.run(command,"layers_receipt_recovery_001",timeout_s=240,rss_limit_bytes=4*1024**3)
    if process["returncode"]: raise RuntimeError("receipt_recovery_failed_preserve_attempt")
    receipt=read(OUTPUT/"WORKER_RECEIPT.json")
    if receipt["rendered_frames"]!=0 or receipt["verified_existing_frames"]!=4:
        raise ValueError("recovery_repeated_render")
    binding=artifact(ROOT/"m6_orbit_signed_geometry_019/private/BOUND.json"); bound=read(check(binding))
    check(bound["source"]); check(bound["prior_initial_model"])
    image_rows=[]
    for row in receipt["images"]:
        raw=check(row["image"]).read_bytes(); cleaned=neutral_png(raw); pixels=read_png_rgb(raw)
        if not np.array_equal(pixels,read_png_rgb(cleaned)): raise ValueError("neutralization_changed_pixels")
        destination=OUTPUT/"images"/row["layer"]/(row["role"]+".png"); destination.parent.mkdir(parents=True,exist_ok=True)
        with destination.open("xb") as stream: stream.write(cleaned)
        image_rows.append(dict(row,raw_render=row["image"],image=artifact(destination),
            RGB_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),samples=int(pixels.size)))
    recovery=fresh(OUTPUT/"RECOVERY.json",dict(cause="Inherited output-path root remained 016 only when the first worker wrote its final receipt.",
        first_process=prior_process,recovery_process=process,original_worker=artifact(OUTPUT/"recovery/blender_layers_attempt001.py"),
        original_controller=artifact(OUTPUT/"recovery/render_layers_attempt001.py"),
        first_process_rendered_frames=4,recovery_rendered_frames=0,
        no_geometry_or_camera_or_style_change=True,per_frame_original_wall_s="unavailable because first receipt write failed",
        note="The original four actual PNGs are retained. Recovery rebuilt the same RAM-only source mapping and exact camera metadata without rendering or saving."))
    result=dict(status="four_layer_frames_rendered",cycle_id="M6-ORBIT-LAYER-WITNESS-020",source_binding=binding,
        initial_model=bound["prior_initial_model"],original_model=bound["source"],packet=bound["packet"],
        components=artifact(OUTPUT/"COMPONENTS.json"),mappings=receipt["mappings"],images=image_rows,original_appearance=bound["before"],
        worker=worker,job=job_ref,worker_receipt=artifact(OUTPUT/"WORKER_RECEIPT.json"),process=process,
        first_process=prior_process,recovery=recovery,process_monitor=artifact(monitor_source),new_Blender_processes=2,
        rendered_frames=4,geometry_saves=0,scene_changes_only_in_RAM=True,style=old_job["style"],
        original_transparency_evaluated=False,
        transparency_scope="Opaque neutral retained geometry only; original appearance is separately retained.",
        no_A_B_ray_depths_computed=True,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
        all_Blender_wall_s=prior_process["full_process_wall_s"]+process["full_process_wall_s"])
    fresh(OUTPUT/"RENDER_LAYERS.json",result)
    print(json.dumps(dict(status=result["status"],descriptor=str(OUTPUT/"RENDER_LAYERS.json"),images=[r["image"]["path"] for r in image_rows])))


if __name__=="__main__": main()
