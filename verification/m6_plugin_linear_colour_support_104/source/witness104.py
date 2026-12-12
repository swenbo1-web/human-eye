"""Isolated Cycles filtering probe. All geometry is retained, no .blend can be written."""
from pathlib import Path
from time import perf_counter_ns
import sys

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import source104 as src

SIZE = 65
N = SIZE//2


def geometry(entry, atlas_size):
    with np.load(src.check(entry["native"]),allow_pickle=False) as native:
        xyz = native["points"] @ native["world"][:3,:3].T + native["world"][:3,3]
        uv = native["uv"].astype(float).reshape(-1,3,2)*atlas_size
        uv[:,:,1] = atlas_size-uv[:,:,1]
        return xyz, native['faces'], uv


def locate(uv, where):
    possible = np.where((uv.min(1)<=where).all(1)&(uv.max(1)>=where).all(1))[0]
    hits = []
    for i in possible:
        weights = np.r_[where,1] @ np.linalg.inv(np.c_[uv[i],np.ones(3)])
        if np.all(weights>0):
            hits.append((int(i),weights))
    hit, = hits
    return hit


def register(group, folder):
    from PIL import Image
    cases = src.read(src.RAW/"PUBLIC.json")[group]
    arrays=[]
    for key in ('texture','healthy'):
        with Image.open(src.check(cases[key]['colour_source']['current']['image'])) as image:
            arrays.append(np.array(image.convert("RGB")))
    rows = np.column_stack(np.where((arrays[0]!=arrays[1]).any(2)))[:,::-1]
    assert len(rows)==197
    edge = arrays[0].shape[0]
    xyz,faces,uv = geometry(cases['texture'],edge)
    def stationary(tag, point, texel, axis, sign, mode):
        f, weights = locate(uv, point)
        tri=faces[f]
        return dict(tag=tag,mode=mode,face=f,weights=weights.tolist(),vertices=tri.tolist(),uv_top=point.tolist(),
                    world=(weights@xyz[tri]).tolist(),axis=axis,direction=sign,texel=list(map(int,texel)))
    tests = []
    for i,label in enumerate(("x","y")):
        for sign,mark in ((-1,"minus"),(1,"plus")):
            tip, = rows[rows[:,i]*sign==max(rows[:,i]*sign)]
            xy = tip.astype(float)+.5
            xy[i] += sign
            tests.append(stationary(label+mark,xy,tip,i,sign,"edge"))
    if group=="cases":
        uv_hit=np.array([.35,.64,.01])@uv[73246]
        tests.append(stationary('witness',uv_hit,[2300,1392],1,1,"center"))
        tests.append(stationary('extension',np.array([uv_hit[0],1393.5]),[2300,1392],1,1,"edge"))
    src.dump(folder/(group+"_PLAN.json"),dict(edge=edge,margin=edge/2**20,tests=tests,
             native=cases['texture']['native'],source=src.pin(src.RAW/'PUBLIC.json')))


def diagnose(root, group, key):
    import bpy
    from mathutils import Vector
    entry=src.read(src.RAW/"PUBLIC.json")[group][key]
    bpy.ops.wm.open_mainfile(filepath=str(src.check(entry['blend'])),load_ui=False,use_scripts=False)
    scene,skin,node=src.actual(entry,'Linear')
    plan=src.read(root.with_name(root.name+"_inputs")/(group+"_PLAN.json"))
    edge=plan['edge']
    xyz,faces,uv=geometry(entry,edge)
    assert list(node.image.size)==[edge,edge]
    graph=skin.data.materials[0].node_tree
    emission=graph.nodes.new('ShaderNodeEmission')
    target,=[n for n in graph.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
    graph.links.new(node.outputs["Color"],emission.inputs["Color"])
    graph.links.new(emission.outputs[0],target.inputs["Surface"])
    scene.render.use_persistent_data=True
    scene.render.image_settings.file_format="OPEN_EXR"
    scene.render.image_settings.color_depth='32'
    scene.render.resolution_x=scene.render.resolution_y=SIZE
    scene.cycles.samples=8
    scene.cycles.max_bounces=0
    scene.cycles.pixel_filter_type='BOX'
    directory=root/group/key
    directory.mkdir(parents=True)
    costs=[]
    for view in ('front','oblique'):
        camera=scene.objects[view]
        scene.camera=camera
        basis=np.array(camera.matrix_world)[:3,:3]
        for rec in plan['tests']:
            idx=rec["face"]
            tri=xyz[faces[idx]]
            point=np.array(rec["world"])
            assert np.allclose(rec["uv_top"],np.asarray(rec["weights"])@uv[idx],rtol=0,atol=1e-9)
            screen=(tri-point)@basis[:,:2]
            inv=np.linalg.inv(np.c_[screen,np.ones(3)])
            gradient=(inv@uv[idx])[:2,rec["axis"]]
            for variant in (("Linear","Closest") if rec["mode"]=="center" else ("fine","wide")):
                # Original view axes. Match magnification to change in atlas units per output sample.
                step={"fine":plan['margin']/4,"wide":.018,"Linear":plan['margin']/2,"Closest":plan['margin']/2}[variant]
                node.interpolation="Closest" if variant=="Closest" else "Linear"
                camera.data.ortho_scale=SIZE*step/np.linalg.norm(gradient)
                camera.location=Vector(point+basis[:,2]*.2)
                bpy.context.view_layer.update()
                cast=bpy.context.evaluated_depsgraph_get()
                ok,hit,_,face,owner,_=scene.ray_cast(cast,camera.location,-Vector(basis[:,2]))
                assert ok and owner.original==skin and face==idx, (rec,face)
                rendered=directory/(view+"_"+rec["tag"]+"_"+variant+".exr")
                assert not rendered.exists()
                scene.render.filepath=str(rendered)
                start=perf_counter_ns()
                assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
                elapsed=perf_counter_ns()-start
                sample=bpy.data.images.load(str(rendered),check_existing=False)
                values=np.array(sample.pixels[:],dtype=np.float32).reshape(SIZE,SIZE,4)
                bpy.data.images.remove(sample)
                assert np.isfinite(values).all() and np.min(values[:,:,3])>.999
                cam=np.array(camera.matrix_world)
                local=(cam[:3,3]-point)@basis[:,:2]
                to_bary=np.diag([camera.data.ortho_scale/SIZE]*2+[1.])
                to_bary[2,:2]=local
                to_bary=to_bary@inv
                info=dict(tag=rec['tag'],native=rec["face"],view=view,variant=variant,axis=rec["axis"],
                     sign=rec["direction"],texel=rec["texel"],filter=node.interpolation,
                     hit_mm=1000*float(np.linalg.norm(np.asarray(hit)-point)),center_hit=list(hit),
                     central_rgb=values[N,N,:3].tolist(),hash_rgb32=src.sha(values[:,:,:3].tobytes()),
                     ortho_scale=camera.data.ortho_scale,matrix=cam.tolist(),to_bary=to_bary.tolist(),
                     to_uv=(to_bary@uv[idx]).tolist(),exr=src.pin(rendered),render_ns=elapsed)
                costs.append(info)
                print(view,rec["tag"],variant,elapsed,flush=True)
    src.dump(directory/"FRAMES.json",dict(frames=costs,samples=scene.cycles.samples,pixel_filter=scene.cycles.pixel_filter_type,
                                         engine=scene.render.engine,blender=bpy.app.version_string,source=src.pin(src.check(entry["blend"]))))
    assert src.check(entry["blend"])


def blender(root):
    for group in ("cases","lee"):
        for key in ("texture","healthy"):
            diagnose(root,group,key)


if __name__=='__main__':
    if '--' in sys.argv:
        blender(Path(sys.argv[-1]))
    else:
        # Freeze plan and queued shots before sampling.
        name=sys.argv[1]
        plan=src.RAW/(name+"_inputs")
        assert plan.parent == src.RAW
        plan.mkdir()
        for arm in ("cases","lee"):
            register(arm,plan)
        print(src.run(name,Path(__file__).resolve()))
