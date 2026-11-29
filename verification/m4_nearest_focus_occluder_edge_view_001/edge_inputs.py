"""Freeze unhinted nearest-surface requests and physical fixtures for the independent edge-view review."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import math
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LAST = ROOT.parent / 'M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
PREV = LAST / 'review/admin'
sys.path.insert(0, str(PREV))
from scope_inputs import prior, native_case, SETS
from scope_optics import subject

# Rotation about world Z followed by a rotation of the local workpiece about X, all independent of the product.
# The nominal opening is along local +X. Three walls and a floor constrain other horizontal bearings.
CASES = {
    'h01': (0,0, .64,.078125,'open'),
    'h02': (90,0, .64,.078125,'open'),
    'h03': (180,0,.64,.078125,'open'),
    'h04': (-90,0,.64,.078125,'open'),
    'h05': (32,-26,1.10,.067,'tiled_lip'),
    'h06': (0,0,.64,.078125,'closed'),
    'h07': (117,21,.88,.072,'self_closed'),
    'h08': (117,21,.88,.072,'self_open'),
    'h09': (-54,-18,.90,.038,'second_deck'),
    'h10': (0,0,.64,.078125,'retessellated'),
    'h11': (0,0,.64,.078125,'hidden_roof'),
    'h12': (-126,38,.77,.091,'retessellated'),
    'h13': (19,14,1.4,.0125,'narrow'),
    'h14': (19,14,1.4,.0125,'closed_narrow'),
}
NATIVE = {'r01':('dense','S055','M4_Focal'),'r02':('dense','S034','M4_Focal'),
          'r03':('sculpt',None,'Cube'),'r04':('dense','S034','M4_Far_00')}

def pose(yaw,tilt):
    y,t=map(math.radians,(yaw,tilt))
    clean=lambda x:0. if abs(x)<1e-15 else x
    c,s,ct,st=map(clean,(math.cos(y),math.sin(y),math.cos(t),math.sin(t)))
    return np.array([[c,-s,0.],[s,c,0],[0,0,1.]]) @ np.array([[1.,0,0],[0,ct,-st],[0,st,ct]])

def plate(key,lo,hi,seams=1,flip=False):
    # Vertices are shared at tiled seams. A closed box has six exterior faces, four true perimeter edges per side.
    a=np.array(lo);b=np.array(hi);v=[];rows=[];ids={}
    def vertex(p):
        p=tuple(map(float,p))
        if p not in ids:ids[p]=len(v);v.append(list(p))
        return ids[p]
    for const in range(3):
        u,w=(const+1)%3,(const+2)%3
        for side in (0,1):
            axis=(a[const],b[const])[side]
            nx=seams if const==2 else (seams if u!=2 else 1)
            ny=seams if const==2 else (seams if w!=2 else 1)
            grid=np.empty((ny+1,nx+1),int)
            for j,t in enumerate(np.linspace(a[w],b[w],ny+1)):
                for i,s in enumerate(np.linspace(a[u],b[u],nx+1)):
                    p=np.zeros(3);p[const],p[u],p[w]=axis,s,t
                    grid[j,i]=vertex(p)
            for j in range(ny):
                for i in range(nx):
                    ll,lr,ur,ul=map(int,(grid[j,i],grid[j,i+1],grid[j+1,i+1],grid[j+1,i]))
                    tris=((ll,lr,ul),(lr,ur,ul)) if ((i+j)%2==1)^flip else ((ll,lr,ur),(ll,ur,ul))
                    rows.extend([list(t if side else reversed(t)) for t in tris])
    return dict(object_id=key,name=key,vertices=v,faces=rows)

def merge(a,b):
    offset=len(a['vertices'])
    a['faces'].extend([[i+offset for i in row] for row in b['faces']])
    a['vertices'].extend(b['vertices'])

def make(k, desc):
    yaw,tilt,extent,height,shape=desc
    rotation=pose(yaw,tilt);off=np.array([3./16,-9./32,11./16])
    cap=deepcopy(prior.source('g09',PREV)['capture'])
    cap['meshes']=[];cap['host_identity']['object_instances']={}
    cap['display_snapshot']['objects']=[]
    verts=[[-.042,-.027,0.],[.046,-.027,0.],[-.042,.039,0.]]
    target=dict(object_id='a',name='Component A',vertices=deepcopy(verts),faces=[[0,1,2]])
    ref=dict(object_id='b',name='Component B',vertices=[[x,y,-.03125] for x,y,z in verts],faces=[[0,1,2]])
    half=.40 if shape in ('tiled_lip','retessellated') and yaw!=0 else .29
    left=-.93;right=extent;bottom=-.26;thick=.09375
    seams=3 if shape in ('tiled_lip','retessellated') else 1
    roof=plate('J1',(left,-half,height),(right,half,height+thick),seams,shape=='retessellated')
    extra=[(roof,shape!='hidden_roof'),
           (plate('J2',(left-thick,-half-thick,bottom),(left,half+thick,height+thick)),True),
           (plate('J3',(left,-half-thick,bottom),(right,-half,height+thick)),True),
           (plate('J4',(left,half,bottom),(right,half+thick,height+thick)),True),
           (plate('J5',(left,-half,bottom-thick),(right,half,bottom)),True)]
    if shape in ('closed','self_closed','closed_narrow'):
        extra.append((plate('J6',(right,-half,bottom),(right+thick,half,height+thick)),True))
    if shape in ('tiled_lip','second_deck'):
        extra.append((plate('J7',(right-.13,-half,height*.55),(right+.17,half,height+.125)),True))
    if shape=='second_deck':
        extra.append((plate('J8',(right+.48,-half,.075),(right+.9,half,.20)),True))
    # For the self-occlusion controls the target owns every surface of the box; only triangle 0 is the measured region.
    if shape.startswith('self_'):
        for m,visible in extra:merge(target,m)
        extra=[]
    if shape=='retessellated':
        extra=list(reversed(extra))
    for m,vis in [(target,True),(ref,False),*extra]:
        m['vertices']=(np.asarray(m['vertices'])@rotation.T+off).tolist()
        prior.add_object(cap,m,vis)
    data=dict(id=k,capture=cap,arguments=dict(query=dict(mode='active_observation',
              objects=[{'name':target['name']}],focus={'task_region':{'relation':'nearest_surface','reference':{'name':ref['name']}}}),
              include_image=True,response_detail='full'),clear_direction_world=None)
    prior.rebind(data)
    truth=dict(asset='independent_holdout',target=target['name'],reference=ref['name'],selected_source_index=0,
               shape=shape,yaw=yaw,tilt=tilt,front_edge=right,height=height,half_width=half,back_edge=left,bottom=bottom,
               lip=shape in ('tiled_lip','second_deck'),closed=shape in ('closed','self_closed','closed_narrow'),
               rotation=rotation.tolist(),origin=off.tolist(),source_vertices_local=verts,opening_axis=rotation[:,0].tolist(),
               names_convey_orientation=False,full_scene_bodies=len(cap['meshes']))
    return data,truth

def inputs():
    for k,v in CASES.items():yield k,*make(k,v)
    for k,v in NATIVE.items():yield k,*native_case(k,*v)
    # Include the previous twelve private holdouts as archived regressions, separate from new blind samples.
    old=prior.read(PREV/'TRUTH.json')
    for k in SETS:yield k,prior.source(k,PREV),old[k]

def pin():
    directory=HERE/'holdout_inputs';directory.mkdir(parents=True,exist_ok=False)
    index={};table={}
    for k,data,truth in inputs():
        raw=prior.g.canonical(data);(directory/(k+'.json')).write_bytes(raw)
        index[k]=dict(case=k,sha256=sha256(raw).hexdigest());table[k]=truth
    assert len(index)==30
    assert len({prior.g.canonical(make(k,v)[0]['arguments']) for k,v in CASES.items()})==1
    for filename,data in [(directory/'INDEX.json',index),(HERE/'TRUTH.json',table)]:
        filename.write_bytes(prior.g.canonical(data))
    print('fixed',len(index),sha256((directory/'INDEX.json').read_bytes()).hexdigest())

if __name__=='__main__':
    action=sys.argv[1];site=Path(sys.argv[2]).resolve(strict=True)
    sys.path.insert(0,str(site))
    if action=='pin':pin()
    else:prior.run(HERE,action,site)
