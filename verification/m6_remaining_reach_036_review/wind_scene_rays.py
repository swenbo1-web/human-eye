"""Check gauge landmarks and the lowest point of each measured Fengchi cross-section."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from wind_section import ARCHIVE, CONFIG, read, sha

BLENDER=Path("D:/Tools/blender5.2/blender.exe")


def run_scene(state, output):
    import bpy
    from mathutils import Vector

    reg=read(CONFIG)["local_refine"]["registration"]
    table=read(HERE/"WIND_SECTIONS.json")["stages"][state]["sections"]
    stage=ARCHIVE/"fixture/independent_visual_002"/state
    with np.load(stage/"EVALUATED.npz") as native:
        points=native["points"].astype(float)@native["matrix_world"][:3,:3].T+native["matrix_world"][:3,3]
        faces=native["native_triangles"];polygons=native["native_polygons"]
    source=read(stage/"NATIVE_REOPEN.json")
    assert Path(bpy.data.filepath).resolve()==Path(source["input"]["path"]).resolve()
    obj=bpy.data.objects[reg["object_name"]]
    if obj.mode!="OBJECT":
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.mode_set(mode="OBJECT")
    graph=bpy.context.evaluated_depsgraph_get()
    scene=bpy.context.scene
    results={}
    for name,record in table.items():
        if record["status"]!="sampled_subject_surface":
            continue
        marks=[]
        for role,mark in zip(("left","center","right"),record["landmarks"],strict=True):
            face=mark["face"]
            marks.append((role,np.asarray(mark["barycentric"])@points[faces[face]],[face]))
        low=record["lowest_on_profile"]
        marks.append(("lowest",np.asarray(low["world"]),low["native_faces"]))
        for role,expected,source_faces in marks:
            label="center" if role=="center" else name+"_"+role
            if label in results:
                assert np.linalg.norm(np.array(results[label]["expected_world"])-expected)<1e-10
                continue
            origin=Vector((reg["visibility_ray"]["origin_world"][0],expected[1],expected[2]))
            hit,location,normal,polygon,owner,transform=scene.ray_cast(graph,origin,Vector((-1,0,0)),
                                                                       distance=reg["visibility_ray"]["max_distance_world"])
            deviation=float(np.linalg.norm(np.asarray(location)-expected)*1000) if hit else None
            expected_polys=sorted({int(polygons[face]) for face in source_faces})
            ok=bool(hit and owner and owner.name==obj.name and polygon in expected_polys and deviation<=.002)
            results[label]={"registered_skin_first_polygon_match":ok,"expected_faces":source_faces,"expected_polygons":expected_polys,
                             "actual_object":owner.name if hit else None,"actual_polygon":polygon if hit else None,
                             "expected_world":expected.tolist(),"hit_location_world":list(location) if hit else None,"error_mm":deviation}
    output.write_bytes(json.dumps({"pid":os.getpid(),"version":bpy.app.version_string,"scene":scene.name,
        "saved_source_sha256":source["input"]["sha256"],"rays":results},indent=2).encode())


def all_states():
    overview={}
    for state in ("before","light","subtle"):
        stage=ARCHIVE/"fixture/independent_visual_002"/state
        pin=read(stage/"NATIVE_REOPEN.json")["input"]
        blend=Path(pin["path"])
        assert sha(blend)==pin["sha256"]
        with tempfile.TemporaryDirectory(prefix="he036_planning_rays_") as d:
            folder=Path(d);out=folder/"RAYS.json";env=os.environ.copy()
            for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS","TMP","TEMP"):
                dest=folder/key;dest.mkdir();env[key]=str(dest)
            env["PYTHONDONTWRITEBYTECODE"]="1"
            args=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",str(blend),
                  "--python-exit-code","3","--python",str(Path(__file__).resolve()),"--",state,str(out)]
            started=perf_counter()
            process=subprocess.run(args,cwd=folder,env=env,capture_output=True,timeout=100)
            if process.returncode:
                raise RuntimeError((process.stdout+process.stderr).decode("utf8",errors="replace")[-2400:])
            item=read(out)
            item.update(wall_seconds=perf_counter()-started,exit_code=process.returncode)
            assert sha(blend)==pin["sha256"] and len(item["rays"])==7
            overview[state]=item
    (HERE/"WIND_SCENE_RAYS.json").write_bytes((json.dumps(overview,indent=2)+"\n").encode())
    print({s:sum(r["registered_skin_first_polygon_match"] for r in v["rays"].values()) for s,v in overview.items()})


if __name__=="__main__":
    if "--" in sys.argv:
        state,output=sys.argv[sys.argv.index("--")+1:]
        run_scene(state,Path(output))
    else:
        all_states()
