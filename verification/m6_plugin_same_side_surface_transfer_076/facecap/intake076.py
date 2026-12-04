"""Read author Face Cap controls through Blender's real evaluated morph target chain."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_held_out_skin_target_075"/"fixture"))
from inspect075 import AXES,add_camera,column,pin,put,read,render,set_render

SHAPE_VALUES={"eyeSquint_L":.55,"cheekSquint_L":.68}


def import_head(source):
    if pin(source["path"])!=source:
        raise ValueError("Decoded original Face Cap source changed.")
    bpy.ops.import_scene.gltf(filepath=source["path"])
    scene=bpy.context.scene
    head,=[obj for obj in scene.objects if obj.type=="MESH" and obj.data.shape_keys
            and len(obj.data.shape_keys.key_blocks)==53]
    matrix=head.matrix_world.copy()
    scene_names=[(o.name,o.type,bool(o.data.shape_keys) if o.type=="MESH" else False) for o in scene.objects]
    head.parent=None
    head.matrix_world=matrix
    for obj in [x for x in scene.objects if x!=head]:
        bpy.data.objects.remove(obj,do_unlink=True)
    head.animation_data_clear()
    head.data.shape_keys.animation_data_clear()
    scene.frame_set(1)
    head.data.calc_loop_triangles()
    return scene,head,scene_names


def points(head,selected):
    keys=head.data.shape_keys.key_blocks
    for key in keys:
        key.value=selected.get(key.name,0.)
    bpy.context.view_layer.update()
    data=head.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    now=column(data.vertices,"co",3,np.float32).astype(float)
    matrix=np.asarray(head.matrix_world)
    return now@matrix[:3,:3].T+matrix[:3,3]


def run(p):
    tick=perf_counter_ns()
    record=read(p)
    scene,head,names=import_head(record["source"])
    source_open=pin(record["original"]["path"])
    if source_open!=record["original"]:
        raise ValueError("Original author container failed pin.")
    base=points(head,{})
    combinations={k:points(head,{k:value}) for k,value in SHAPE_VALUES.items()}
    pose=points(head,SHAPE_VALUES)
    keys=head.data.shape_keys.key_blocks
    physical=(scene.unit_settings.system,scene.unit_settings.scale_length)
    faces=column(head.data.loop_triangles,"vertices",3,np.int32)
    f=column(head.data.loop_triangles,"polygon_index",1,np.int32)
    loops=column(head.data.loop_triangles,"loops",3,np.int32)
    fit=p.parent/"AUTHOR_EVALUATED.npz"
    np.savez_compressed(fit,neutral=base,posed=pose,faces=faces,face_polygons=f,loops=loops,**combinations)
    extent=np.ptp(base,axis=0)
    center=(base.min(axis=0)+base.max(axis=0))/2
    native_camera=float(extent.max()*1.15)
    set_render(scene,768)
    frames={}
    for label,(back,up) in AXES.items():
        camera=add_camera(scene,label,center,back,up,native_camera)
        camera.data.clip_start=native_camera*.001
        points(head,{})
        neutral=render(scene,p.parent/(label.replace("+","pos").replace("-","neg")+"_neutral.png"),camera)
        points(head,SHAPE_VALUES)
        posed=render(scene,p.parent/(label.replace("+","pos").replace("-","neg")+"_posed.png"),camera)
        frames[label]={"neutral":neutral,"posed":posed}
    combined=np.linalg.norm(pose-base,axis=1)
    readout={"source":record["source"],"original":source_open,"original_objects":names,"head_object":head.name,
             "geometry":pin(fit),"declared_scene_units":physical,"native_points":len(base),"native_triangles":len(faces),
             "shape_names":[x.name for x in keys][1:],"shape_weights":SHAPE_VALUES,"center":center.tolist(),"extent":extent.tolist(),
             "change_each":{k:{"moved":int(np.any(x!=base,axis=1).sum()),"native_world_peak":float(np.linalg.norm(x-base,axis=1).max())}
                            for k,x in combinations.items()},
             "combined_peak_in_native_world":float(combined.max()),"combined_changed_rows":int(np.sum(combined!=0)),
             "views":frames,"clock_ns":perf_counter_ns()-tick}
    put(p.parent/"INTAKE.json",readout)


if __name__=="__main__":
    run(Path(sys.argv[sys.argv.index("--")+1]))
