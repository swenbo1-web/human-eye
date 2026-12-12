"""Blender supplemental controls. Only one new card in each private source."""
import sys
from pathlib import Path
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import source104 as src


def target_points(skin):
    from prepare094 import columns
    mesh=skin.data
    uv=columns(mesh.uv_layers.active.uv,"vector",2,np.float32).reshape(-1,3,2).astype(float)*4096
    uv[:,:,1]=4096-uv[:,:,1]
    xyz=columns(mesh.vertices,"co",3,np.float32)
    world=np.array(skin.matrix_world)
    coordinates=xyz@world[:3,:3].T+world[:3,3]
    native=columns(mesh.polygons,"vertices",3,np.int32)
    center=np.array([2300.5,1392.5])
    boxes=np.where((uv.min(1)<=center).all(1)&(uv.max(1)>=center).all(1))[0]
    located=[]
    for f in boxes:
        bary=np.r_[center,1]@np.linalg.inv(np.c_[uv[f],np.ones(3)])
        if np.all(bary>0):
            located.append((int(f),bary@coordinates[native[f]]))
    first,=located
    f=73246
    return coordinates[native[f]],uv[f],first


def hit(scene,point,view):
    import bpy
    from mathutils import Vector
    cam=scene.objects[view]
    matrix=np.array(cam.matrix_world)
    axis=matrix[:3,2]
    projected=1440*(.5+((point-matrix[:3,3])@matrix[:3,:2])*[1,-1]/cam.data.ortho_scale)
    assert np.all((projected>=0)&(projected<1440))
    origin=point+axis*np.dot(matrix[:3,3]-point,axis)
    result,where,_,face,obj,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(origin),-Vector(axis))
    assert result
    return dict(first=obj.original.name,face=int(face),gap_mm=1000*float(np.linalg.norm(np.array(where)-point)),
                world_point=point.tolist(),hit=list(where),pixel=projected.tolist())


def card(scene,skin,folder,case):
    import bpy
    import prepare094 as base
    xy=np.array([[-1,-1],[1,-1],[1,1],[-1,1]],float)
    if case=="shared":
        material=skin.data.materials[0]
        point=np.array([-.033,-.023,.029])
        quad=point+np.c_[xy,np.zeros(4)]*.006
        uv=np.array([2305.5,2709.5])/4096+xy*13/4096
        obj=base.textural_plate(scene,"Independent UV user",quad.tolist(),material,uv.tolist())
        assert obj.data.materials[0]==skin.data.materials[0]
        bpy.context.view_layer.update()
        views=[hit(scene,point,role) for role in ("front","oblique")]
        assert all(v["first"]==obj.name for v in views)
        src.dump(folder/"OWNER_CHECK.json",dict(views=views,material_shared=True,uv=uv.tolist(),quad=quad.tolist()))
        return
    assert case=="foreground"
    tri,uv,(face,center)=target_points(skin)
    point=np.array([.35,.64,.01])@tri
    centroid=np.array([.30978368161311154,.6564655750207096,.03375074336617897])@tri
    quad=point+np.c_[xy*.000003,np.full(4,.003)]
    w=np.c_[quad[:,:2],np.ones(4)]@np.linalg.inv(np.c_[tri[:,:2],np.ones(3)])
    top=w@uv
    assert w.min()>0 and top[:,1].min()>1393.00390625 and top[:,1].max()<1393.5
    material=bpy.data.materials.new("Matte foreground")
    material.diffuse_color=(.09,.1,.11,1)
    obj=base.textural_plate(scene,"Foreground card",quad.tolist(),material)
    bpy.context.view_layer.update()
    views={}
    for role in ("front","oblique"):
        record={key:hit(scene,pt,role) for key,pt in (("offset",point),("centroid",centroid),("center",center))}
        assert record["centroid"]["first"]==skin.name and record["centroid"]["face"]==73246
        assert record["center"]["first"]==skin.name and record["center"]["face"]==face
        assert record["offset"]["first"]==(obj.name if role=="front" else skin.name)
        views[role]=record
    src.dump(folder/"OWNER_CHECK.json",dict(texel=[2300,1392],quad=quad.tolist(),projected_barycentric=w.tolist(),
                                             projected_top_left=top.tolist(),views=views))


def build(root):
    old=src.read(src.OLD)
    primary=src.read(src.RAW/"PUBLIC.json")
    entries={}
    for name in ("shared","foreground"):
        entry=src.build(root/name,old["cases"]["texture"],name,card)
        src.attach(entry,primary["cases"]["healthy"])
        entries[name]=entry
    src.dump(root/"CONTROLS.json",dict(cases=entries,box=primary['box']))


if __name__=="__main__":
    if '--' in sys.argv:
        build(Path(sys.argv[-1]))
    else:
        folder=src.run(sys.argv[1],Path(__file__).resolve())
        print(src.duplicate(src.pin(folder/"CONTROLS.json"),src.RAW/"CONTROLS.json"))
