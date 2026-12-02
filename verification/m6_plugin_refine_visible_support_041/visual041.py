"""Same-optics triptychs and conservative pixel-source evidence from actual closed files."""
from __future__ import annotations

import argparse
from hashlib import sha1
import importlib
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit041 import (BASELINE, DOSES, PRIOR, ROOT, candidate_path, current_fixture,
                      independent_tools, pin, read, resolved_regions, write)


def worker(job_path, folder):
    import bpy

    audit = independent_tools()
    sys.path.insert(0,str(HERE.parent/"m6_plugin_local_refine_entry_021"))
    import fixture_native as native

    job=read(job_path)
    source=Path(job["source"]["path"])
    assert source==Path(bpy.data.filepath) and pin(source)==job["source"]
    renderer=PRIOR/"stock/src"/audit.RENDER_RELATIVE
    data=renderer.read_bytes()
    assert sha1(f"blob {len(data)}".encode("ascii")+bytes(1)+data).hexdigest()==audit.RENDER_GIT_BLOB
    package=types.ModuleType("_m6_visible_support_render")
    package.__path__=[str(renderer.parent)]
    sys.modules[package.__name__]=package
    module=importlib.import_module(package.__name__+".local_refine_visual")
    scene=bpy.context.scene
    obj=scene.objects[job["registration"]["object_name"]]
    if obj.mode!="OBJECT":
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.mode_set(mode="OBJECT")
    state=native.current(obj)
    assert state.digest==job["evaluated_file_geometry_sha256"]
    meshes,appearance,_=module.context(scene,obj,state.digest)
    started=perf_counter_ns()
    frames=module._render(job["optics"],scene,meshes,folder,("target_angle","portrait","closeup"),lambda:None)
    repeated=folder/"repeated"
    repeated.mkdir()
    repeat=module._render(job["optics"],scene,meshes,repeated,("closeup",),lambda:None)["closeup"]
    assert pin(source)==job["source"] and native.current(obj).digest==state.digest
    assert module.context(scene,obj,state.digest)[1]==appearance
    write(folder/"RENDER.json",{"pid":os.getpid(),"source":job["source"],"renderer":pin(renderer),
           "visible_geometry_sha256":state.digest,"frame":[scene.frame_current,scene.frame_subframe],
           "images":frames,"closeup_repeat":repeat,"repeat_closeup_bytes_exact":frames["closeup"]["sha256"]==repeat["sha256"],
           "render_wall_ns":perf_counter_ns()-started})


def front_face_centers(world, triangles, camera, eps):
    """Assign only robust interior pixel centers with unique first native triangles."""
    width,height=camera["full_resolution"]
    matrix=np.linalg.inv(np.asarray(camera["world_camera"]))
    view=world@matrix[:3,:3].T+matrix[:3,3]
    scale=width/camera["scale"]
    xy=np.column_stack((width/2+view[:,0]*scale,height/2-view[:,1]*scale))
    packed=xy[triangles]
    lower=np.maximum(0,np.floor(packed.min(axis=1))).astype(int)
    upper=np.minimum([width,height],np.ceil(packed.max(axis=1))).astype(int)
    depth=np.full((height,width),-np.inf)
    next_depth=depth.copy()
    ids=np.full((height,width),-1,dtype=np.int32)
    margin=np.zeros_like(depth)
    for row in np.flatnonzero((upper>lower).all(axis=1)):
        z=view[triangles[row],2]
        if (z<=-8).all() or (z>=-.01).all():
            continue
        uv=packed[row]
        u,v=uv[1:]-uv[0]
        det=u[0]*v[1]-u[1]*v[0]
        if abs(det)<1e-10:
            continue
        x0,y0=lower[row]
        x1,y1=upper[row]
        py,px=np.ogrid[y0:y1,x0:x1]
        dx,dy=px+.5-uv[0,0],py+.5-uv[0,1]
        b=(v[1]*dx-v[0]*dy)/det
        c=(u[0]*dy-u[1]*dx)/det
        a=1-b-c
        inward=np.minimum(np.minimum(a,b),c)
        d=a*z[0]+b*z[1]+c*z[2]
        hit=(inward>=-1e-12) & (d> -8) & (d< -.01)
        window=np.s_[y0:y1,x0:x1]
        top,second=depth[window],next_depth[window]
        wins=hit & (d>top)
        others=hit & ~wins
        second[wins]=top[wins]
        second[others]=np.maximum(second[others],d[others])
        top[wins]=d[wins]
        ids[window][wins]=row
        longest=max(np.linalg.norm(uv[(i+1)%3]-uv[i]) for i in range(3))
        margin[window][wins]=inward[wins]*abs(det)/longest
    ids[(margin<1) | ~(depth>next_depth+eps)]=-1
    return ids


def rgb(path):
    from PIL import Image

    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"),dtype=np.int16)


def pixel_counts(left, right, stable):
    values=np.max(np.abs(left-right),axis=2)[stable]
    return {"count":int(len(values)),
            "channel_delta_ge_1":int(np.count_nonzero(values>=1)),
            "channel_delta_ge_4":int(np.count_nonzero(values>=4)),
            "channel_delta_ge_10":int(np.count_nonzero(values>=10)),
            "max_channel_delta":int(values.max(initial=0))}


def compose(reg, oracle, snapshots, receipts, out):
    from PIL import Image, ImageDraw

    comparison={}
    for role in ("target_angle","portrait","closeup"):
        photos=[receipt["images"][role] for receipt in receipts]
        camera=photos[0]["camera"]
        assert all(im["camera"]==camera for im in photos)
        pictures=[Image.open(im["path"]).convert("RGB") for im in photos]
        w,h=pictures[0].size
        assert all(im.size==(w,h) for im in pictures)
        page=Image.new("RGB",(3*w,h+34),"#eceff2")
        draw=ImageDraw.Draw(page)
        for i,(pic,tag) in enumerate(zip(pictures,("Before","Prior stroke","Visible-support draft"))):
            page.paste(pic,(i*w,34))
            draw.text((i*w+10,10),tag,fill="#19242e")
        file=out/(role+"_three_poses.png")
        page.save(file)
        comparison[role]={"original_size_triptych":pin(file),"source_pngs":[pin(im["path"]) for im in photos],
                          "camera":camera}
        if role!="closeup":
            continue
        assert all(not x["occluders"] for x in snapshots)
        subjects=[mesh["subject"] for mesh in snapshots]
        triangles=subjects[0]["triangles"]
        ids=[front_face_centers(mesh["world"],triangles,camera,2e-6/reg["units_m"]) for mesh in subjects]
        tracks=resolved_regions(triangles,reg,oracle)
        before,old,new=[rgb(photo["path"]) for photo in photos]
        repeat=rgb(receipts[2]["closeup_repeat"]["path"])
        measurements={}
        for name,rows in tracks.items():
            keep=(ids[2]==ids[1]) & (ids[2]==ids[0]) & np.isin(ids[2],rows)
            measurements[name]={"native_faces":len(rows),"before_to_old":pixel_counts(before,old,keep),
                                 "before_to_new":pixel_counts(before,new,keep),"old_to_new":pixel_counts(old,new,keep),
                                 "same_file_repeat_control":pixel_counts(new,repeat,keep)}
        comparison[role].update({"native_source_color_counts":measurements,
              "attribution":"pixel centers with same unique nearest native triangle in all three scenes and edge margin; excludes seams, ties, silhouette",
              "render_numerics":"geometry-directed pixel membership; exact pixel color differences do not determine the light/shader cause or appearance quality"})
    return comparison


def run(destination):
    audit=independent_tools()
    destination.mkdir(parents=True,exist_ok=False)
    base,reg=current_fixture()
    lens=read(ROOT/"intake/SEAM_CAMERA.json")
    compare_inputs={}
    for dose in DOSES:
        compare_inputs["prior_"+dose]=BASELINE/f"wind_open_{dose}"
        compare_inputs["candidate_"+dose]=candidate_path(dose)
    scenes={"before":(base["assets"]["wind"]["asset"],audit.old_reopen("before")["evaluated_geometry_sha256"])}
    for name,path in compare_inputs.items():
        cold=read(path/"cold_scene/NATIVE_REOPEN.json")
        scenes[name]=(cold["input"],cold["evaluated_geometry_sha256"])
    worker_receipts={}
    results={}
    for name,(source,digest) in scenes.items():
        leaf=destination/name
        leaf.mkdir()
        job={"source":source,"registration":reg,"evaluated_file_geometry_sha256":digest,"optics":lens["optics"]}
        audit._run_blender(audit.BLENDER,job,leaf,150,worker=__file__,required_result="RENDER.json")
        rendered=read(leaf/"RENDER.json")
        assert rendered["frame"]==reg["frame"]
        if name in compare_inputs:
            old=read(compare_inputs[name]/"CASE.json")
            for role in ("target_angle","portrait"):
                assert old["photos"][role+"_preview"]["sha256"]==rendered["images"][role]["sha256"]
                assert old["photos"][role+"_preview"]["camera"]==rendered["images"][role]["camera"]
        results[name]=rendered
        worker_receipts[name]={"render":pin(leaf/"RENDER.json"),"exit":pin(leaf/"CLOSED.json")}
    final={}
    for dose in DOSES:
        folder=destination/("show_"+dose)
        folder.mkdir()
        oracle=read(ROOT/"intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"][dose]
        a,b=(compare_inputs[lab+"_"+dose] for lab in ("prior","candidate"))
        snapshots=[audit.load_snapshot(p) for p in (audit.CAPTURE/"before",a/"cold_scene",b/"cold_scene")]
        states=[results[i] for i in ("before","prior_"+dose,"candidate_"+dose)]
        final[dose]=compose(reg,oracle,snapshots,states,folder)
    write(destination/"RESULT.json",{"status":"pass","source_framing":pin(ROOT/"intake/SEAM_CAMERA.json"),
             "same_light_and_normal_registered_camera_pixels":True,"anatomical_side":lens["character_side"],
             "close_view_width_mm":lens["width_mm"],"states":worker_receipts,"comparisons":final,
             "same_scene_closeup_all_repeats_exact":all(x["repeat_closeup_bytes_exact"] for x in results.values()),
             "process_wall_ns":sum(read(p["exit"]["path"])["wall_ns"] for p in worker_receipts.values())})


if __name__=="__main__":
    if "--" in sys.argv:
        worker(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument("destination",type=Path)
        run(cli.parse_args().destination)
