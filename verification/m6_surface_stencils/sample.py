"""Isolated Blender extraction. Topology and evaluated positions only.

Only an evaluator gets to use the unmodified dense positions. No control cage
positions are exported. No material, shape key or object is saved from this scene.
"""
from pathlib import Path
import hashlib, json, os, sys
import numpy as np
import bpy

ROOT=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT.parent/'m6_surface_completion'))
from head_views import HEADS, SHA, read_only


def check(b):
    if not b:
        raise ValueError('acquisition mismatch')


def sha(a):
    return hashlib.sha256(a).hexdigest()


def vals(source,attr,n,dtype='<i4'):
    a=np.empty(len(source)*n,dtype=dtype)
    source.foreach_get(attr,a)
    return a.reshape(-1,n) if n>1 else a


def capture(src,folder,k,level,kind='cc'):
    o,info=read_only(src,HEADS[int(k[1:])-1])
    cage=o.data.copy()
    obj=bpy.data.objects.new('Audit',cage)
    nv=len(cage.vertices)
    nf=len(cage.polygons)
    start=vals(cage.polygons,'loop_start',1)
    corner=vals(cage.loops,'vertex_index',1)
    mark='parent_quadrilateral'
    check(cage.attributes.get(mark) is None)
    parent=cage.attributes.new(mark,'INT','FACE')
    parent.data.foreach_set('value',np.arange(nf,dtype='<i4'))
    # Sharpness and pre-existing layers are evidence, not authorization.
    extra={}
    for x in ('crease_edge','crease_vert'):
        a=cage.attributes.get(x)
        if a:
            extra[x]=vals(a.data,'value',1,'<f4')
    m=obj.modifiers.new('Audited subdivision','SUBSURF')
    m.levels=level
    m.subdivision_type='SIMPLE' if kind=='linear' else 'CATMULL_CLARK'
    m.show_only_control_edges=False
    m.use_limit_surface=kind!='nonlimit'
    if m.use_limit_surface:
        m.quality=6
    m.use_creases=True
    bpy.context.scene.collection.objects.link(obj)
    deps=bpy.context.evaluated_depsgraph_get()
    dense=obj.evaluated_get(deps).data
    labels=vals(dense.attributes[mark].data,'value',1)
    pos=vals(dense.vertices,'co',3,'<f4')
    start2=vals(dense.polygons,'loop_start',1)
    loops=vals(dense.loops,'vertex_index',1)
    check(np.all(start2==4*np.arange(len(labels))) and len(loops)==4*len(labels))
    face=loops.reshape(-1,4)
    check(np.all((labels>=0)&(labels<nf)) and
          np.array_equal(np.bincount(labels,minlength=nf),np.diff(np.r_[start,len(corner)])*4**(level-1)))
    check(len(pos)>nv and np.isfinite(pos).all() and np.all((face>=0)&(face<len(pos))))
    topo=dict(offset=np.r_[start,len(corner)].astype('<i4'),ids=corner,labels=labels,faces=face,**extra)
    file=folder/(k+'_'+kind+'.npz')
    with file.open('xb')as f:
        np.savez_compressed(f,xyz=pos,**topo)
    return dict(name=k,kind=kind,type=m.subdivision_type,level=m.levels,quality=m.quality,
                limit=m.use_limit_surface,crease={x:int(np.count_nonzero(v))for x,v in extra.items()},
                coarse_points=nv,parents=nf,points=len(pos),faces=len(face),base=info['coords'],
                coords=sha(pos.tobytes()),topo=sha(b''.join(x.tobytes()for x in topo.values())),
                file=sha(file.read_bytes()),mesh=file.name)


if __name__=='__main__':
    src,folder,spec=sys.argv[-3:]
    src,folder=Path(src),Path(folder)
    check(sha(src.read_bytes())==SHA)
    rows=[]
    for token in spec.split(','):
        name,kind,level=token.split('/')
        row=capture(src,folder,name,int(level),kind)
        rows.append(row)
        print(row,flush=True)
    check(sha(src.read_bytes())==SHA)
    with (folder/'SOURCE.json').open('x',encoding='utf-8',newline='\n')as f:
        json.dump(dict(protocol=sha(Path(__file__).read_bytes()),source=SHA,rows=rows,
                       blender=bpy.app.version_string),f,sort_keys=True,separators=(',',':'))
        f.write('\n')
