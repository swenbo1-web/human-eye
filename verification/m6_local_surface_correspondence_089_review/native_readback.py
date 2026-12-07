"""Fresh background Blender. Inspect retained inputs and the fixed candidate's original visibility samples."""
import json
from pathlib import Path
import sys
import types
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

sys.dont_write_bytecode = True


def run():
    job = json.loads(Path(sys.argv[-1]).read_bytes())
    opened = []
    for item in job["sources"]:
        bpy.ops.wm.open_mainfile(filepath=item["source"]["path"], load_ui=False, use_scripts=False)
        obj = bpy.data.objects[item["object_name"]].evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = obj.data
        mesh.calc_loop_triangles()
        xyz = np.empty(len(mesh.vertices)*3,np.float32)
        mesh.vertices.foreach_get("co",xyz)
        faces = np.empty(len(mesh.loop_triangles)*3,np.int32)
        mesh.loop_triangles.foreach_get("vertices",faces)
        m = np.array(obj.matrix_world)
        world = xyz.reshape(-1,3).astype(float) @ m[:3,:3].T + m[:3,3]
        with np.load(item["native"]["path"], allow_pickle=False) as z:
            assert np.array_equal(faces.reshape(-1,3),z["triangles"])
            assert np.allclose(world,z["world"],rtol=0.,atol=2e-9)
        opened.append(dict(path=item["source"]["path"],vertices=len(world),triangles=len(faces)//3))

    # Replay just the existing five probes around the corner with zero displacement.
    package=types.ModuleType("human_eye_plugin")
    package.__path__=[str(Path(job["product_root"])/"human_eye_plugin")]
    sys.modules["human_eye_plugin"]=package
    from human_eye_plugin import local_refine_guided_reference_native as guided
    from human_eye_plugin import local_refine_expression_native as shape
    from human_eye_plugin import local_refine_material_native as material
    from human_eye_plugin.local_refine_material_correspondence import MaterialIndex
    c,h = job["diagnostic_sources"]
    arch = guided._history(h)
    spec=job["config"]
    config=spec["expression_repair"]
    front,side = shape._cameras(config)
    with np.load(c["native"]["path"],allow_pickle=False) as n:
        world,faces,slots = n["world"],n["triangles"],n["material_slots"]
    index = MaterialIndex(world,faces,slots,arch[2],arch[1],arch[4],1000.,lambda:None)
    corner = job["corner"]
    probes = []
    for face_id in np.flatnonzero((faces==corner).any(axis=1)):
        patch = index.patch(int(face_id))
        assert patch is not None
        i = int(np.flatnonzero(faces[face_id]==corner)[0])
        point = .985*patch[0][i]+.015*patch[0].mean(axis=0)
        obs,why = guided._historic(arch,h["skin_material_slots"],front,side,front.pixels(point),.008/1000.)
        hit,_,row,_ = arch[0].ray_cast(Vector(front.origin(front.pixels(point))),front.direction,guided.coarse.FAR)
        other,_,other_row,_ = arch[0].ray_cast(Vector(side.origin(side.pixels(np.array(hit,dtype=float)))),side.direction,guided.coarse.FAR)
        children = sorted(int(k) for k in patch[1])
        common = np.intersect1d(arch[1][row],arch[1][other_row])
        assert row!=other_row and row in children and other_row in children and len(common)==2
        a,b=arch[2][common].astype(float)
        u=float(np.dot(point-a,b-a)/np.dot(b-a,b-a))
        distance=float(np.linalg.norm(point-(a+u*(b-a)))*1000.)
        assert 0.<u<1. and distance<.0001 and arch[4][row]==arch[4][other_row]==0
        probes.append(dict(original_triangle=int(face_id), historical_children=children,
                           historical_front=int(row),historical_oblique=int(other_row),
                           both_hits_in_parent=row in children and other_row in children,
                           first_hit_error_mm=float((hit-other).length*1000.),
                           common_interior_edge_distance_mm=distance,common_edge_material_slot=int(arch[4][row]),
                           passed=bool(obs is not None and obs[0] in children and np.linalg.norm(obs[3]-point)<=.008/1000.),
                           reason=why))
    # Replay the production eligibility routine for the two ends of the limiting edge.
    # Reopen the private current source itself and request no modelling operation.
    bpy.ops.wm.open_mainfile(filepath=c["source"]["path"],load_ui=False,use_scripts=False)
    obj=bpy.data.objects[c["object_name"]]
    live=guided.native.mesh_read(obj)
    with np.load(config["references"][0]["path"],allow_pickle=False) as n:
        history={"points_mm":n["world_mm"],"triangles":n["faces"]}
    requested=np.zeros(len(live.points),dtype=bool)
    requested[[corner,36328]]=True
    spec["deadline_ns"]=perf_counter_ns()+15_000_000_000
    _,visible,_=material.trial_support(spec,config,obj,live,history,requested,front,side,1000.)
    assert not visible[corner] and visible[36328]
    assert np.array_equal(guided.native.mesh_read(obj).world,live.world)
    Path(job["out"]).write_text(json.dumps({"opened":opened,"diagnostic_corner":corner,"five_archived_probes":probes,
                                           "replayed_original_eligibility":{"36316":False,"36328":True}}),encoding="utf-8")


run()
