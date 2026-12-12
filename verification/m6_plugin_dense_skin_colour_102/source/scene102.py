"""Blender private fixture. Use the exact previous studio, native records and rendering path."""
import json
import time
from pathlib import Path
import sys
from hashlib import sha256

import bpy
import numpy as np


sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'m6_plugin_skin_appearance_layer_094/fixture'))
import prepare094 as lee

lee.SIZE = 4096
RGBA_EXPECTED='20f30c0c8123dfee940e13af5e73fc15b98cecefef1e1cbdcfbc396263ea7025'
LINEAGE='Face by Artec Group inc., Artec 3D, CC BY 3.0. Original PLY aligned to 076 pose, original JPEG decoded to lossless RGB. Studio and colour variants made for private verification.'


def source_images(root, cfg):
    ref=root/'reference.png'
    cur=root/'current.png'
    jpg=bpy.data.images.load(cfg['public_texture']['path'],check_existing=False)
    raw=lee.read_rgb(jpg)
    assert raw.shape==(4096,4096,3) and lee.data_signature(raw[::-1])==RGBA_EXPECTED
    lee.write_rgb(ref,raw)
    xy=[]
    current=raw.copy()
    for x in range(2297,2314):
        for y in range(1378,1395):
            if (x-2305)**2+(y-1386)**2>64: continue
            row=4095-y
            r, g, _ = map(int,raw[row,x])
            current[row,x,0]=r+48 if r<=207 else r-48
            current[row,x,1]=g-36 if g>=36 else g+36
            xy.append([x,y])
    assert np.count_nonzero((raw!=current).any(2))==len(xy)==197
    lee.write_rgb(cur,current)
    for image, data in ((cur,current),(ref,raw)):
        confirm=bpy.data.images.load(str(image),check_existing=False)
        assert np.array_equal(lee.read_rgb(confirm),data)
    lee.save(root/'ATLAS.json',dict(original=lee.pin(ref),current=lee.pin(cur),original_rgb_sha=RGBA_EXPECTED,
                                     current_rgb_sha=lee.data_signature(current[::-1]),size=[4096,4096],
                                     source_decode='Blender '+bpy.app.version_string+' JPEG to RGB8, then RGB lossless'))
    secret=root/'private'
    secret.mkdir()
    lee.save(secret/'DAMAGE.json',dict(top_left_ij=xy,damage_pixels=len(xy)))


def stage(target,cfg,case,base):
    start=time.perf_counter_ns()
    leaf=target/case
    leaf.mkdir()
    bpy.ops.wm.open_mainfile(filepath=cfg['scene']['path'])
    scene=bpy.context.scene
    skin=scene.objects[lee.OBJECT]
    mesh=skin.data
    for obj in list(scene.objects):
        if obj.type in ('CAMERA','LIGHT'):
            bpy.data.objects.remove(obj,do_unlink=True)
    with np.load(cfg['points']['path'],allow_pickle=False) as data:
        uv=data['uv']
        faces=lee.columns(mesh.polygons,'vertices',3,np.int32)
        assert np.array_equal(faces,data['faces']) and not mesh.uv_layers
        matrix=np.array(skin.matrix_world)
        xyz=lee.columns(mesh.vertices,'co',3,np.float32)
        world=xyz.astype(np.float64)@matrix[:3,:3].T+matrix[:3,3]
        assert np.max(np.abs(world-data['world']))<2.e-8
    assert len(mesh.loops)==900000 and xyz.shape==(150002,3) and len(faces)==300000
    assert np.array_equal(lee.columns(mesh.loops,'vertex_index',1,np.int32).ravel(),faces.ravel())
    if case=='wrong_uv':
        face=cfg['permission'][0]
        uv[face]=np.roll(uv[face],1,axis=0)
    layer=mesh.uv_layers.new(name=lee.UV_MAP)
    layer.uv.foreach_set("vector",uv.ravel())
    layer.active_render=True
    mesh.update()
    assert np.array_equal(lee.columns(layer.uv,'vector',2,np.float32),uv.reshape(-1,2))
    file=base/('reference.png' if case=='healthy' else 'current.png')
    image=bpy.data.images.load(str(file),check_existing=False)
    image.name='Registered base colour'
    image.pack()
    assert sha256(image.packed_file.data).hexdigest()==lee.pin(file)['sha256']
    if not len(mesh.materials): mesh.materials.append(bpy.data.materials.new("Registered surface"))
    assert len(mesh.materials)==1 and all(p.material_index==0 for p in mesh.polygons)
    material=lee.setup_material(mesh,image)
    studio=lee.lights(scene,False)
    cameras=cfg['views']
    lee.camera_objects(scene,cameras)
    lee.configure_render(scene,1440)
    if case in ('shared','foreground'):
        import control102
        control102.add(scene,skin,material,uv,world,faces,case,leaf)
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    blend=leaf/'INPUT.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    native, signatures=lee.native_arrays(skin,leaf/'NATIVE.npz')
    studio_pin=lee.save(leaf/'STUDIO.json',studio)
    entry=dict(blend=lee.pin(blend),source_gallery=None,object_name=lee.OBJECT,material_slot=0,uv_map=lee.UV_MAP,
               views={name:dict(meta,file=None) for name,meta in cameras.items()},
               coarse_boxes={'front':cfg['box']},writable_faces=cfg['permission'],protected_faces=cfg['protected_ring'],
               texel_interpolation="Closest",lineage=LINEAGE,
               colour_source=dict(current=dict(image=lee.pin(file),packed_sha256=lee.pin(file)['sha256']),
                                  reference=dict(image=lee.pin(base/'reference.png'),
                                   provenance=dict(public_texture=cfg['public_texture'],source_ply=cfg['source_ply'],
                                                   native_health=cfg['scene'],license=cfg['license']))),
               native=native,native_signatures=signatures,studio=studio_pin,
               frame=[scene.frame_current,scene.frame_subframe],units_m=scene.unit_settings.scale_length)
    lee.save(leaf/'REGISTRATION.json',entry)
    lee.save(leaf/'TIMING.json',dict(elapsed_ns=time.perf_counter_ns()-start))
    return entry


def run():
    first=time.perf_counter_ns()
    path,mode,*extra = sys.argv[sys.argv.index("--")+1:]
    root=Path(path)
    cfg=json.loads((root.parent/'origin/REGISTRATION.json').read_bytes())
    for key in ('scene','points','public_texture','source_ply','license','previous_helpers'):
        assert lee.pin(Path(cfg[key]['path']))==cfg[key]
    if mode=='primary':
        source_images(root,cfg)
        cases={k:stage(root,cfg,k,root) for k in ('texture','healthy')}
        assert cases['texture']['native_signatures']==cases['healthy']['native_signatures']
    elif mode=='controls':
        base=root.parent/extra[0]
        cases={k:stage(root,cfg,k,base) for k in extra[1:]}
    elif mode=='render':
        return lee.process_render(root,extra)
    elif mode=='publish':
        return lee.publish(root)
    else:
        raise ValueError(mode)
    lee.save(root/'BASE.json',dict(cases=cases,elapsed_ns=time.perf_counter_ns()-first,image_dimensions=[1440,1440]))
    lee.process_render(root,list(cases))
    if mode=='primary': lee.publish(root)


if __name__=='__main__': run()
