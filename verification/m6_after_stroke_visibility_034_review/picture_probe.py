"""Screen-space changes on native triangles, in the two accepted ordinary 034 files."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
OLD = ROOT.parent/"M6-PLUGIN-REFINE-POINT-VISIBILITY-033"
ROLES = ("front","target_angle","portrait")
SUBPIXELS = ((.5,.5),(.05,.05),(.95,.05),(.05,.95),(.95,.95))


def read(p):
    return json.loads(Path(p).read_bytes())


def write(p,value):
    Path(p).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode())


def largest_cluster(pixels):
    remaining = set(map(tuple,pixels))
    largest = 0
    while remaining:
        pending = [remaining.pop()]
        size = 0
        while pending:
            x,y = pending.pop()
            size += 1
            near = remaining.intersection((x+i,y+j) for i in (-1,0,1) for j in (-1,0,1))
            remaining.difference_update(near)
            pending.extend(near)
        largest = max(largest,size)
    return largest


def native_worker(query):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from types import ModuleType

    pkg = ModuleType("m6_review034")
    pkg.__path__ = [str(ROOT/"candidate/src/human_eye_plugin")]
    sys.modules[pkg.__name__] = pkg
    from m6_review034 import local_refine_native as native

    obj = bpy.data.objects[query["subject"]]
    cfg = read(Path(query["slot"])/"LIVE_CENTER_TRANSITION_032.json")["local_refine"]
    allowed = np.isin(np.arange(len(obj.data.vertices)),cfg["center_permission"]["vertices"])
    hard = np.isin(np.arange(len(allowed)),sum(cfg["registration"]["hard_regions"].values(),[]))
    assert not (allowed & hard).any()
    assert [a.name for a in bpy.context.scene.objects if a.type == "MESH" and not a.hide_render] == [obj.name]
    assert obj.visible_get() and sha256(Path(bpy.data.filepath).read_bytes()).hexdigest() == query["file_sha256"]
    layers = list(obj.data.shape_keys.key_blocks)
    assert len(layers) == 3 and layers[2].relative_key == layers[1] and layers[1].relative_key == layers[0]
    origins = {}
    for role,data in query["views"].items():
        cam = data["camera"]
        w,h = cam["full_resolution"]
        assert w == h
        ox,oy = (cam["crop"] or [0,0])[:2]
        m = np.array(cam["world_camera"])
        right,up,back = m[:3,:3].T
        assert np.allclose(m[:3,:3].T @ m[:3,:3],np.eye(3),atol=2e-6)
        xy = np.asarray(data["changed_xy"],dtype=float).reshape(-1,1,2) + [ox,oy] + np.array(SUBPIXELS)[None,:,:]
        xy = (xy/np.array([w,h])-.5)*cam["scale"]
        start = m[:3,3] + xy[:,:,0,None]*right - xy[:,:,1,None]*up
        origins[role] = (start, Vector(-back))
        if role == "target_angle":
            for mark in query["angle_registration"]:
                q = np.asarray(mark["point_world"]) - m[:3,3]
                expected = (np.array([q@right,-q@up])/cam["scale"]+.5)*w - [ox,oy]
                assert np.linalg.norm(expected-mark["image_xy"]) < .002
    seen = {k:[] for k in ROLES}
    raw = {}
    for label,values,archive in (("source",(0,0),"ORIGINAL_NATIVE"),("medium",(1,0),"SELECTED_MEDIUM"),
                                  ("trial",(1,1),"ACTUAL_TRIAL")):
        layers[1].value,layers[2].value = values
        bpy.context.view_layer.update()
        mesh = native.mesh_read(obj)
        with np.load(Path(query["slot"])/(archive+"_ARRAYS.npz"),allow_pickle=False) as z:
            for arr,key in ((mesh.world,"world"),(mesh.points,"evaluated"),(mesh.base,"source"),
                            (mesh.faces,"triangles"),(mesh.loops,"loops"),(mesh.polygons,"polygons"),(mesh.matrix,"matrix")):
                assert arr.shape == z[key].shape and arr.tobytes() == z[key].tobytes(), (label,key)
        raw[label] = mesh
        if label == "source":
            continue
        tree = BVHTree.FromPolygons(mesh.world.tolist(),mesh.faces.tolist(),all_triangles=True)
        dg = bpy.context.evaluated_depsgraph_get()
        for role,(origins_role,direction) in origins.items():
            hits = np.full((len(origins_role),len(SUBPIXELS)),-1,dtype=np.int32)
            for i,row in enumerate(origins_role):
                for j,start in enumerate(row):
                    origin = Vector(start)
                    hit,pos,_,poly,owner,_ = bpy.context.scene.ray_cast(dg,origin,direction)
                    loc,_,face,_ = tree.ray_cast(origin,direction)
                    if (hit and owner.original == obj and face is not None and mesh.polygons[face] == poly
                            and (pos-loc).length * cfg["registration"]["units_m"] <= .000002):
                        hits[i,j] = face
            seen[role].append(hits)
    changed = np.any(raw["medium"].points.view("u4") != raw["trial"].points.view("u4"),axis=1)
    assert not changed[~allowed].any() and not changed[hard].any()
    out = {"views":{}, "verified_saved_states":3,"moved":int(changed.sum()),"hard_protected_points":int(hard.sum())}
    for role,(before,after) in seen.items():
        data = query["views"][role]
        counts = Counter()
        examples = {}
        fixed_outside = []
        for i, hits in enumerate(np.concatenate((before,after),axis=1)):
            face = int(hits[0])
            cat = "edge_or_unresolved"
            if face >= 0 and np.all(hits == face):
                ids = raw["trial"].faces[face]
                if changed[ids].any():
                    cat = "face_with_moving_vertex"
                elif hard[ids].all():
                    cat = "fixed_face_all_vertices_hard_protected"
                elif hard[ids].any():
                    cat = "fixed_face_on_protection_boundary"
                elif not allowed[ids].any():
                    cat = "fixed_face_all_vertices_outside_permitted_stroke"
                else:
                    cat = "fixed_face_touching_permitted_stroke"
                example = {"xy":data["changed_xy"][i], "channel_delta":data["channel_delta"][i],
                           "source_triangle":face,"source_vertices":ids.tolist()}
                if cat not in examples or example["channel_delta"] > examples[cat]["channel_delta"]:
                    examples[cat] = example
            counts[cat] += 1
            if cat == "fixed_face_all_vertices_outside_permitted_stroke":
                fixed_outside.append(data["changed_xy"][i])
        out["views"][role] = {"counts":dict(counts),"examples":examples,"pixel_counts":data["pixel_counts"],
                             "largest_8_connected_fixed_outside_group":largest_cluster(fixed_outside),
                             "max_channel_delta":data["max_delta"],"compared_pixels":data["total_pixels"],
                             "png_sha256":data["png_sha256"]}
    return out


def prepare(family,temp):
    from PIL import Image

    slot = ROOT/"engineering/candidate_001"/(family+"_open")
    images = read(slot/"COMPLETE.json")
    versions = [read(ROOT/"engineering/stock_002"/(family+"_open")/"COMPLETE.json")["images"],
                read(OLD/"engineering/candidate_verified"/(family+"_open")/"COMPLETE.json")["images"]]
    verified = read(slot/"PRODUCT_REOPEN.json")
    keep = Path(verified["verification"]["readback"]["path"])
    q = {"slot":str(slot),"subject":verified["verification"]["readback"]["object"],
         "file_sha256":verified["saved_file"]["sha256"],"views":{},
         "angle_registration":[m[k] for m in images["body"]["regional_sampling"]["marks"] for k in ("before","preview")]}
    for role in ROLES:
        pair = [images["images"][role+"_"+s] for s in ("before","preview")]
        assert pair[0]["camera"] == pair[1]["camera"]
        rgb = []
        for item in pair:
            path = Path(item["file"]["path"]); payload = path.read_bytes()
            assert sha256(payload).hexdigest() == item["file"]["sha256"]
            for old in versions:
                historical = old[item["role"]]
                assert historical["camera"] == item["camera"] and Path(historical["file"]["path"]).read_bytes() == payload
            with Image.open(path) as im:
                rgb.append(np.asarray(im.convert("RGB"),dtype=np.int16))
        diff = np.abs(rgb[0]-rgb[1]).max(axis=2)
        yy,xx = np.nonzero(diff >= 4)
        q["views"][role] = {"camera":pair[0]["camera"],"changed_xy":np.column_stack((xx,yy)).tolist(),
                           "channel_delta":diff[yy,xx].tolist(),"max_delta":int(diff.max()),"total_pixels":int(diff.size),
                           "pixel_counts":{k:int((diff>=k).sum()) for k in (1,2,4,8)},
                           "png_sha256":[item["file"]["sha256"] for item in pair]}
    path=temp/(family+".json")
    write(path,q)
    return keep,path


def main():
    out = {}
    for family in ("face","richie"):
        with tempfile.TemporaryDirectory(prefix="m6-034-picture-") as name:
            temp = Path(name)
            blend,query = prepare(family,temp)
            args = ["D:/Tools/blender5.2/blender.exe","--background","--factory-startup","--disable-autoexec","-t","2",
                    str(blend),"--python-exit-code","66","--python",str(Path(__file__).resolve()),"--",str(query)]
            env = os.environ | {"BLENDER_USER_RESOURCES":str(temp/"profile"),"PYTHONDONTWRITEBYTECODE":"1"}
            proc = subprocess.run(args,capture_output=True,timeout=120,env=env)
            if proc.returncode:
                raise RuntimeError((proc.stdout+proc.stderr).decode("utf-8","replace")[-1500:])
            out[family] = read(query.with_suffix(".result"))
    write(HERE/"PICTURE_READBACK.json",out)


if __name__ == "__main__":
    if "--" in sys.argv:
        path = Path(sys.argv[sys.argv.index("--")+1])
        write(path.with_suffix(".result"),native_worker(read(path)))
    else:
        main()
