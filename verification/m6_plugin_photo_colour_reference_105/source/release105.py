"""Seal current-only packed copies, with signed camera and history photo provenance."""
from pathlib import Path
from copy import deepcopy
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common105 import *


def short(row):
    return {k:row[k] for k in ('path','sha256')}


def camera(v):
    return {k:v[k] for k in ('world_camera','scale','full_resolution')}

def blocks(raw):
    import zlib
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    offset=8
    while offset<len(raw):
        n=int.from_bytes(raw[offset:offset+4],'big')+12
        b=raw[offset:offset+n]
        assert len(b)==n and zlib.crc32(b[4:-4])==int.from_bytes(b[-4:],'big')
        yield b
        offset+=n

def photo(src,dest,report):
    raw=check(src).read_bytes()
    retained=[]
    evidence=[]
    for part in blocks(raw):
        kind=part[4:8]
        remove=kind in (b'tEXt',b'iTXt',b'zTXt') and part[8:].startswith(b'File\0')
        if not remove:
            retained.append(part)
        evidence.append([kind.decode('ascii'),len(part),sha(part),remove])
    assert sum(removed for *_,removed in evidence)<=1
    clean=raw[:8]+b"".join(retained)
    assert list(blocks(clean))==retained
    with dest.open("xb") as f:
        f.write(clean)
    stamp=pin(dest)
    report.append(dict(source=src,published=stamp,sections=evidence))
    return stamp

def verify(d,data):
    from PIL import Image
    all_rows=[]
    for proof in sorted(d.glob('*_PROOF.json')):
        for row in read(proof)['png']:
            a,b=[check(row[k]) for k in ('source','published')]
            def idat(p):
                return b''.join(v for v in blocks(p.read_bytes()) if v[4:8]==b'IDAT')
            assert idat(a)==idat(b)
            before,after=(np.asarray(Image.open(p).convert("RGB")) for p in (a,b))
            assert np.array_equal(before,after) and before.shape==(1440,1440,3)
            all_rows.append(dict(**row,rgb=sha(before.tobytes()),idat=sha(idat(b))))
    defects=[]
    for file in (OUT/d.name).rglob('*'):
        if not file.is_file(): continue
        raw=file.read_bytes().lower()
        for needle in (b'healthy',b'vault',b'm6-plugin-linear-colour',b'm6-plugin-held-out',
                       b'private_score',b'primary_001',b'controls_pending'):
            if needle in raw: defects.append((str(file),needle.decode()))
    put(d/'PNG_AND_PATHS.json',dict(photos=all_rows,defects=defects))
    assert not defects,defects


def arrays(d,item,obj,prefix,light=False):
    import prepare094 as base
    got,sign=base.native_arrays(obj,d/(prefix+".npz"))
    with np.load(check(got),allow_pickle=False) as n, np.load(check(item["native"]),allow_pickle=False) as old:
        rows={k:n[k] for k in n.files}
        assert set(rows)==set(old.files)-{"texel_interpolation"}
        assert old['texel_interpolation'].item()=='Linear'
        diff=[k for k in n.files if not np.array_equal(rows[k],old[k])]
        assert diff==(['lighting'] if light else [])
        rows['texel_interpolation']=np.array('Linear')
    return sign,rows


def context(scene,obj,node,item,rows):
    import bpy
    cameras={}
    for role in VIEWS:
        cam=scene.objects[role]
        stamps=dict(world_camera=np.array(cam.matrix_world).tolist(),scale=cam.data.ortho_scale,
                    full_resolution=[scene.render.resolution_x,scene.render.resolution_y])
        assert cam.data.type=='ORTHO' and stamps==camera(item['views'][role])
        cameras[role]=stamps
    mat=obj.material_slots[0].material
    assert len(mat.node_tree.nodes)==4 and len(mat.node_tree.links)==3
    params=[]
    for n in mat.node_tree.nodes:
        for q in n.inputs:
            if q.is_linked or not hasattr(q,'default_value'): continue
            value=q.default_value
            params.append([n.type,q.identifier,list(value) if hasattr(value,"__len__") else value])
    cyc=scene.cycles
    view=scene.view_settings
    settings=[cameras,scene.render.engine,scene.render.resolution_percentage,cyc.device,cyc.seed,
              cyc.max_bounces,cyc.samples,cyc.use_denoising,cyc.pixel_filter_type,scene.render.filter_size,
              view.view_transform,view.look,view.exposure,view.gamma,scene.display_settings.display_device]
    lights=[[s.name,s.data.type,s.data.energy,list(s.data.color),np.array(s.matrix_world).tolist()]
             for s in scene.objects if s.type=='LIGHT']
    world=scene.world
    if world.use_nodes:
        for n in world.node_tree.nodes:
            if n.type=='BACKGROUND':
                lights.append([list(n.inputs[0].default_value),n.inputs[1].default_value])
    return dict(surface={k:rows[k] for k in ('points','faces','uv','normals','materials')},
        non_colour_material=[params,node.extension,node.projection,node.interpolation,node.image.colorspace_settings.name,
                             list(node.image.size),obj.data.uv_layers.active.name],
        illumination=[rows['lighting'],lights],render_settings=settings,
        pose=[scene.frame_current,scene.frame_subframe,scene.unit_settings.scale_length,rows['world']])


def replace(obj,node,path):
    import bpy
    original=node.image
    name=original.name
    data=path.read_bytes()
    fresh=bpy.data.images.load(str(path),check_existing=False)
    fresh.colorspace_settings.name='sRGB'
    fresh.filepath_raw="//"+"_"*512
    fresh.filepath_raw="//TEXTURE.png"
    fresh.pack(data=data,data_len=len(data))
    node.image=fresh
    bpy.data.images.remove(original,do_unlink=True)
    fresh.name=name
    assert fresh.packed_file and sha(fresh.packed_file.data)==sha(data)


def export(d,folder,kind,item,ref,src,build=None):
    import bpy
    import prepare094 as base
    history=folder/'archive'
    history.mkdir(parents=True)
    proof=dict(old=item['blend'],historical=ref['blend'],current_texture=src)
    scene,obj,node=openfile(ref)
    refsign,n=arrays(d,ref,obj,kind+'_historical')
    proof['old_context']=context(scene,obj,node,ref,refsign)
    historical_native=copy(ref['native'],history/'NATIVE.npz')
    scene,obj,node=openfile(item)
    entry=deepcopy(item)
    del entry['lineage']
    entry['colour_source']={}
    atlas=copy(src,folder/'TEXTURE.png')
    entry['colour_source']['current']=dict(image=atlas,packed_sha256=atlas['sha256'])
    replace(obj,node,check(atlas))
    scene.render.filepath="//"+"_"*512
    scene.render.filepath="//current.png"
    scene.render.use_stamp=False
    if kind=='light':
        scene.objects['Studio key 0'].data.energy*=.65
        bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    work=folder/'INPUT.blend'
    assert not work.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(work),relative_remap=False,compress=False)=={'FINISHED'}
    entry['blend']=pin(work)
    scene,obj,node=openfile(entry)
    proof['single_packed']=[(im.source,im.filepath,bool(im.packed_file)) for im in bpy.data.images]
    proof['paths']=list(bpy.utils.blend_paths(absolute=False,packed=True))
    proof['external']=list(bpy.utils.blend_paths(absolute=False,packed=False))
    assert proof['paths']==['//TEXTURE.png'] and not proof['external']
    assert [im for im in bpy.data.images if im.source!='VIEWER']==[node.image]
    assert not bpy.data.libraries and not bpy.data.texts and not bpy.data.node_groups
    assert not obj.data.shape_keys and not obj.modifiers and not obj.animation_data
    assert len(obj.data.materials)==1
    sign,rows=arrays(d,item,obj,kind+'_current',kind=='light')
    entry['native_signatures']=sign
    if kind=='light':
        with (folder/'NATIVE.npz').open('xb') as f:
            np.savez_compressed(f,**rows)
        entry['native']=pin(folder/'NATIVE.npz')
        studio=read(check(item['studio']))
        old,=[q for q in studio['lights'] if q['name']=='Studio key 0']
        old['energy']=scene.objects[old['name']].data.energy
        entry['studio']=put(folder/'STUDIO.json',studio)
    else:
        entry['native']=copy(item['native'],folder/'NATIVE.npz')
        entry['studio']=copy(item['studio'],folder/'STUDIO.json')
    proof['current_context']=context(scene,obj,node,entry,sign)
    same={k:a==proof['old_context'][k] for k,a in proof['current_context'].items()}
    assert [k for k in same if not same[k]]==(['illumination'] if kind=='light' else [])
    stamps=dict(kind='same_surface_photo_pair_v1',id='same-side-source',input_sha256=entry['blend']['sha256'],
        **{k:entry[k] for k in ('frame','uv_map','object_name','material_slot')},
        views={},current_native_sha256=entry['native']['sha256'],historical_native_sha256=historical_native['sha256'],matching_context=same)
    if build is not None:
        before,after=build(kind,scene,obj,node,entry,ref,d)
    else:
        before,after=item['views'],ref['views']
    hist=deepcopy(after)
    photos={}
    proof["png"]=[]
    for role in VIEWS:
        a=photo(before[role]['file'],folder/(role+'.png'),proof["png"])
        b=photo(after[role]['file'],history/(role+'.png'),proof["png"])
        view=entry['views'][role]
        assert camera(view)==camera(hist[role])
        view.update(file=a,image_ref=base.role_image_ref("current",role,check(a)),elapsed_ns=before[role]['elapsed_ns'])
        hist[role].update(file=b,image_ref=base.role_image_ref("archive",role,check(b)))
        stamps['views'][role]=dict(camera=camera(view),current_sha256=a['sha256'],history_sha256=b['sha256'])
        photos[role]=dict(file=short(b),camera=camera(view))
    pairing=put(folder/'PAIR.json',stamps)
    entry['colour_source']['reference']=dict(id=stamps['id'],native=short(historical_native),
        photos=photos,trusted_for_restoration=True,restoration_requested=True,registration=short(pairing))
    current=base.gallery_source(entry,entry['views'],'Current registered skin')
    history_row=deepcopy(current)
    history_row.update(source=pairing,native=historical_native,views=hist,origin='Same skin, earlier registered photographs',
                       appearance_sha256=sha(json.dumps(photos,sort_keys=True).encode()))
    entry['source_gallery']=put(folder/'GALLERY.json',dict(cases={'artec':{'sources':dict(current=current,historical=history_row)}}))
    proof['confirmed']=dict(views=stamps,current=entry['blend'],photo_only=entry['source_gallery'])
    put(d/(kind+'_PROOF.json'),proof)
    return entry


def main(d):
    frozen=read(OLD/'PUBLIC.json')
    data={k:frozen[k] for k in ('box','lee_box')}
    for family,tag in [('cases','artec'),('lee','lee')]:
        row=frozen[family]
        entry=export(d,OUT/d.name/tag,tag,row['texture'],row['healthy'],row['texture']['colour_source']['current']['image'])
        data[family]=dict(texture=entry)
    put(d/'PUBLIC.json',data)


if __name__=='__main__':
    if '--' in sys.argv:
        main(Path(sys.argv[-2]))
    else:
        check(read(VAULT/'FREEZE.json')['frozen'])
        d=launch(sys.argv[1],Path(__file__).resolve(),"publish")
        verify(d,read(d/'PUBLIC.json'))
        print(copy(pin(d/'PUBLIC.json'),OUT/'PUBLIC_002.json'))
