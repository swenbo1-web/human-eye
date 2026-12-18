"""Factory Blender only. A trial, withdrawal and second pass in a scratch copy.

The owner supplies a private bench plan. This file has no MCP access or authority
to change a live window. Rendering uses the same two registered Workbench cameras.
"""
import math
import os
from pathlib import Path
import sys
import time
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,verify,loaded,pin,save,hashed

LAYERS = {'A':'Uniform fraction','E':'Matched limits','B':'Protected fit','D':'Protected fit with normal bounds'}


def array(group,field,channels,dtype="f"):
    result = np.empty((len(group),channels),dtype=dtype)
    group.foreach_get(field,result.ravel())
    return result


def info(obj):
    import bpy
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    state = dict(world=array(mesh.vertices,"co",3),faces=array(mesh.loop_triangles,"vertices",3,"i"),
                 vertex=array(mesh.vertex_normals,"vector",3),corner=array(mesh.corner_normals,"vector",3),
                 loops=array(mesh.loops,"vertex_index",1,"i")[:,0],
                 slots=array(mesh.polygons,"material_index",1,"i")[:,0])
    need(np.array_equal(np.array(evaluated.matrix_world),np.eye(4)) and
         np.isfinite(state["vertex"]).all() and len(state["world"])==len(state["vertex"]) and
         np.isfinite(state["corner"]).all() and len(state["corner"])==len(state["loops"]) and
         len(state["corner"])==3*len(state["faces"]))
    return state


def identical(a,b):
    return all(np.array_equal(a[k],b[k]) for k in a)


def stamps(x):
    return {k:hashed(np.ascontiguousarray(v).tobytes()) for k,v in x.items()}


def angles(a,b,mask):
    err = np.any(a!=b,axis=1)
    u,v = a.astype(float),b.astype(float)
    den = np.sum(u*v,axis=1)
    d = np.degrees(np.arctan2(np.linalg.norm(np.cross(u,v),axis=1),den))
    return dict(changed=int(err.sum()),held_changed=int(err[mask].sum()),
                peak_deg=float(d.max(initial=0.)),held_peak_deg=float(d[mask].max(initial=0.)))


def pack(job,current,key,w,mask):
    import bpy
    obj,baseline,tri = job
    if w is not None:
        current.value = w
    data = info(obj)
    for name in ("loops","slots","faces"):
        need(np.array_equal(data[name],baseline[name]),name+" altered")
    base,actual = baseline["world"],data["world"]
    ref = base+np.float32(w)*(key-base)
    need(np.array_equal(actual[:,:2],base[:,:2]))
    mismatch = np.any(actual!=ref,axis=1)
    changed = np.any(actual!=base,axis=1)
    held = mask
    vc = angles(baseline["vertex"],data["vertex"],held)
    cc = angles(baseline["corner"],data["corner"],held[data["loops"]])
    risk = held[tri].any(axis=1)
    res = dict(weight=w,stamps=stamps(data),different_from_predicted=int(mismatch.sum()),
         max_difference_mm=float(np.max(abs(ref.astype(float)-actual))*1000),changed=int(changed.sum()),
         vertex=vc,corner=cc,held_moved=int(changed[held].sum()),
         held_incident_changed=int(changed[tri[risk]].sum()))
    if w==0.:
        need(identical(data,baseline),"off-state altered")
    need(not res["held_incident_changed"] and not res["held_moved"] and
         not vc["held_changed"] and not cc["held_changed"],"normal protection failed")
    # Mismatches stay visible. An endpoint that differs from the certified
    # endpoint cannot pass to save. Intermediate differences allow FMA.
    if w==1.:
        need(not res["different_from_predicted"],"endpoint differs from forecast")
    return data,res


def take(out,tag):
    import bpy
    scene = bpy.context.scene
    need(scene.render.engine=="BLENDER_WORKBENCH" and scene.render.resolution_percentage==100 and
         scene.render.resolution_x==scene.render.resolution_y==640)
    files = {}
    prev = (scene.camera,scene.render.filepath)
    for view in ("front","oblique"):
        scene.camera = scene.objects[view]
        dest = out/(tag+"_"+view+".png")
        need(not dest.exists())
        scene.render.filepath = str(dest)
        bpy.context.view_layer.update()
        need("FINISHED" in bpy.ops.render.render(write_still=True))
        files[view] = pin(dest)
    scene.camera,scene.render.filepath = prev
    bpy.context.view_layer.update()
    return files


def start(src):
    import bpy
    need("FINISHED" in bpy.ops.wm.open_mainfile(filepath=str(verify(src)),load_ui=False,use_scripts=False))
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    scene = bpy.context.scene
    obj = scene.objects["Registered surface"]
    need(scene.camera.name=="front" and not obj.modifiers and obj.data.users==1
         and not obj.data.has_custom_normals and scene.unit_settings.scale_length==1.0)
    return obj


def layer(obj,method,key):
    need(obj.data.shape_keys is None)
    first = obj.shape_key_add(name="Basis",from_mix=False)
    name = LAYERS[method]
    block = obj.shape_key_add(name=name,from_mix=False)
    need(block.relative_key==first and obj.data.shape_keys.use_relative)
    block.data.foreach_set('co',key.ravel())
    obj.data.update()
    obj.active_shape_key_index = 1
    block.value = 0.
    return block


def test(folder,identity,mode):
    import bpy
    started = time.perf_counter()
    bench = folder/'BENCH.json'
    need(not bpy.data.filepath and bpy.app.background and pin(bench)['sha256']==identity)
    spec = read(bench)
    need(verify(spec["worker"])==Path(__file__).resolve() and spec["experiment"]=="axial_self_generated")
    now = loaded(spec["current"])
    source = verify(now["source"])
    need(source.name=="INPUT.blend" and source.parent.name=="current" and source.parent.parent.name=="sources")
    need(source.parent.parent.parent.name==spec["site"] and source.parent.parent.parent.parent.name=="trial01")
    need(not folder.is_relative_to(source.parent) and folder.is_absolute())
    with np.load(verify(now["native"]),allow_pickle=False) as m:
        baseline = m["world"].astype('f')
        faces = m["triangles"]
    methods = spec["methods"]
    keep = spec["keep"]
    assert_method = loaded(spec["formula"])
    need(keep in methods and len(set(methods))==len(methods) and set(methods)<=set(LAYERS))
    with np.load(verify(spec["keys"]),allow_pickle=False) as f:
        vertices = f["vertices"]
        need(vertices.tolist()==spec["free"] and len(np.unique(vertices))==len(vertices))
        keys = {}
        for name in methods:
            key = baseline.copy()
            key[vertices,2] = f[name]
            need(hashed(key[:,2].tobytes())==spec['signatures'][name])
            keys[name] = key
    raw = np.ones(len(baseline),dtype=bool)
    raw[spec["active"]] = False
    raw |= baseline[:,0].astype('d')*1000.<=-2.75
    frozen = raw.copy()
    frozen[faces[raw[faces].any(axis=1)]] = True
    need(np.array_equal(np.flatnonzero(~frozen),vertices))
    model = folder/('Study-'+spec['site']+'-'+keep+'.blend')
    if mode=="preview":
        need(not model.exists())
        obj = start(now["source"])
        need(obj.data.shape_keys is None)
    elif mode=="cold":
        receipt = read(folder/'PREVIEW.json')
        need(verify(receipt['model'])==model and receipt['pid']!=os.getpid())
        obj = start(receipt['model'])
        blocks = obj.data.shape_keys.key_blocks
        active = blocks[LAYERS[keep]]
        need(active.value==1. and len(blocks)==2 and active.relative_key==blocks[0])
        need(np.array_equal(array(active.data,"co",3),keys[keep]))
        need(np.array_equal(array(blocks[0].data,"co",3),baseline))
        initial_load = info(obj)
        active.value = 0.
    else:
        raise ValueError(mode)
    before = info(obj)
    need(np.array_equal(before["world"],baseline) and np.array_equal(before["faces"],faces))
    need(np.array_equal(before["loops"],faces.ravel()))
    job = obj,before,faces
    report = dict(pid=os.getpid(),blender=bpy.app.version_string,site=spec['site'],plan=pin(bench),
        stage=mode,before=stamps(before),held=int(raw.sum()),holds_incident=int(frozen.sum()),
        held_corner_count=int(raw[before['loops']].sum()),keys={},source=now["source"],script_execution=False)
    if mode=="preview":
        for arm in methods:
            t = time.perf_counter()
            block = layer(obj,arm,keys[arm])
            off,zero = pack(job,block,keys[arm],0.,raw)
            on,active_result = pack(job,block,keys[arm],1.,raw)
            pictures = take(folder,arm) if spec["render"] else {}
            need(identical(on,info(obj)))
            off,_ = pack(job,block,keys[arm],0.,raw)
            obj.shape_key_clear()
            need(obj.data.shape_keys is None and identical(before,info(obj)),"withdrawal failed")
            report['keys'][arm] = dict(on=active_result,images=pictures,off=zero,withdrawal=True,
                                        seconds=time.perf_counter()-t)
        block = layer(obj,keep,keys[keep])
        on,active_result = pack(job,block,keys[keep],1.,raw)
        need(active_result==report["keys"][keep]["on"])
        need(not model.exists())
        need("FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(model),compress=True,check_existing=True))
        need(identical(on,info(obj)))
        report.update(repeated=True,model=pin(model))
    else:
        need(stamps(before)==receipt["before"] and stamps(initial_load)==receipt["keys"][keep]["on"]["stamps"])
        records = {}
        for i in range(17):
            w = i/16
            _,res = pack(job,active,keys[keep],w,raw)
            records[str(i)] = res
        report["samples"] = records
        off,_ = pack(job,active,keys[keep],0.,raw)
        on,res = pack(job,active,keys[keep],1.,raw)
        need(identical(initial_load,on))
        report.update(restored=res,model=pin(model))
        if spec["render"]:
            report["cold_images"] = take(folder,'cold')
            need(identical(on,info(obj)))
        need(report["model"]==receipt["model"])
    need(pin(source)==now["source"])
    report['seconds']=time.perf_counter()-started
    print(save(folder/(mode.upper()+'.json'),report))


if __name__=="__main__":
    p,raw_key,mode = sys.argv[sys.argv.index('--')+1:]
    test(Path(p).resolve(strict=True),raw_key,mode)
