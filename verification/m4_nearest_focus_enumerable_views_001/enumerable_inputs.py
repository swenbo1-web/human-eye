"""Fixed public task, independently generated screens and a source-bound high-density distractor."""
from hashlib import sha256
from pathlib import Path
import math
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[2] / 'M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001' / 'review/admin'
sys.path.insert(0, str(PREVIOUS))
from allocation_inputs import prior, sheet, project_xy

DENSE = HERE.parents[2] / 'archive/he_m4_dense_sweep_integrated_native_startup_001/slots/P1/TERMINAL_SOURCE.json'
DENSE_SHA = '3cdb270694e6d7096dfd3554b6a19edea5a3891a1ee76d35d204e8713c916a06'
# A through-window in one direction and a physically separate aperture in a competing direction.
WINDOWS = {
 'e01': ('q62',0,1,(4,4),(-1,3),(3,4),(2,1),.8125),
 'e02': ('q62',1,2,(3,6),(1,-3),(5,3),(-2,2),1.1875),
 'e03': ('q66',2,0,(5,5),(-2,1),(3,5),(3,-1),1.5),
 'e04': ('q66',0,2,(6,6),(1,3),(2,7),(-1,2),.75),
 'e05': ('q66',1,0,(4,5),(2,-2),(4,4),(-2,0),1.3125),
 'e06': ('q62',2,0,(3,5),(-2,-1),(3,5),(0,3),1.25),
}
SINGLES = {
 'e07': ('q62',1,'long_baseline_pair',2,8,(1,3)),
 'e08': ('q66',2,'long_baseline_pair',3,5,(-2,1)),
 'e09': ('q66',0,'same_owner_closed',3,6,(0,-3)),
 'e10': ('q62',2,'two_inclines',7,6,(2,-2)),
 'e11': ('q66',1,'distant_pair',4,6,(-3,-1)),
 'e12': ('q62',0,'two_islands',4,5,(-1,3)),
 'e13': ('q62',2,'rgb_edge',7,5,(1,-2)),
 'e14': ('q62',2,'rgb_edge',7,5,(1,-2)),
}
SPECS = dict(WINDOWS,**SINGLES)

def paired(k,spec):
    base,first,second,h0,d0,h1,d1,depth=spec
    d,_,_=prior.base_scene(base)
    poses=prior.proposed_poses(base)
    f,g=poses[first],poses[second]
    holes=[]
    for pose,(height,width),shift in [(f,h0,d0),(g,h1,d1)]:
        visible,_=prior.full_mask(d['capture'],pose,'Piece',0)
        anchor=np.argwhere(visible).mean(axis=0)+shift
        holes.append(prior.rectangle_in_target(visible,height,width,anchor))
    p,q=prior.Plane(d,f),prior.Plane(d,g)
    for j,z in enumerate((1/128,.375*depth,depth)):
        x,y,r,b=holes[1]
        pts=np.asarray([project_xy(f,q.point(a,c,z)) for a,c in ((x,y),(r,y),(r,b),(x,b))])
        low,high=pts.min(axis=0),pts.max(axis=0)
        # Three separate physical slabs; window edges are real mesh edges in world coordinates.
        rect=(math.floor(low[0]),math.floor(low[1]),math.ceil(high[0]),math.ceil(high[1]))
        prior.add_object(d['capture'],sheet(p,[holes[0],rect],z,'Plate_'+str(j)),True)
    d.update(id=k,shape='three_plates_two_windows',clear_direction_world=f['target_to_eye_unit'])
    prior.rebind(d)
    return d,dict(base=base,calibration_index=first,secondary_index=second,selected_source_index=0,
                  calibrated_window=list(h0),competing_window=list(h1),world_depths_m=[1/128,.375*depth,depth])

def add_archived_scene(d):
    assert sha256(DENSE.read_bytes()).hexdigest()==DENSE_SHA
    scene=prior.read(DENSE)
    pointsets=[np.asarray(o['evaluated']['vertices_world_m']) for o in scene['objects']]
    extent=np.concatenate(pointsets)
    middle=(extent.max(0)+extent.min(0))/2
    scale=.125/np.max(np.ptp(extent,axis=0))
    origin=np.asarray(d['origin'])
    rot=np.asarray(d['rotation'])
    shift=np.array([2.5,2.25,-.375])
    flags=scene['display_object_mask']
    assert len(flags)==20 and all(flags) and all(o['visible_get'] for o in scene['objects'])
    triangles=0;points=0
    for j,(o,verts) in enumerate(zip(scene['objects'],pointsets)):
        v=((verts-middle)*scale+shift)@rot.T+origin
        faces=o['evaluated']['triangles'];triangles+=len(faces);points+=len(v)
        key='Assembly_'+str(j)
        prior.add_object(d['capture'],dict(object_id=key,name=key,vertices=v.tolist(),faces=faces),True)
    assert (points,triangles)==(3502,6160)
    prior.rebind(d)
    return dict(archived_sha256=DENSE_SHA,object_count=20,points=points,triangles=triangles,scale=scale,
                translation_local=shift.tolist(),paired_control='e13')

def generate(k,spec):
    if k in WINDOWS:return paired(k,spec)
    d,t=prior.case(k,spec)
    if k=='e14':t['added_geometry']=add_archived_scene(d)
    return d,t

def pin(root):
    folder=root/'holdout_inputs';folder.mkdir(parents=True,exist_ok=False)
    index={};truth={}
    for key,spec in SPECS.items():
        data,entry=generate(key,spec)
        raw=prior.g.canonical(data)
        (folder/(key+'.json')).write_bytes(raw)
        index[key]=dict(case=key,sha256=sha256(raw).hexdigest());truth[key]=entry
    (root/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    (folder/'INDEX.json').write_bytes(prior.g.canonical(index))
    assert len({prior.g.canonical(prior.source(k,root)['arguments']) for k in index})==1
    print('fixed',len(index),sha256((folder/'INDEX.json').read_bytes()).hexdigest(),flush=True)

if __name__=='__main__':
    arm,root=sys.argv[1],Path(sys.argv[2])
    if arm=='pin':pin(root)
    else:prior.run(root,arm,Path(sys.argv[3]))
