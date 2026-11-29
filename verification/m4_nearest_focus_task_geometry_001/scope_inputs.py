"""Freeze physical blind scenes and unmodified full captures. No calibration direction is in the public requests."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[2] / 'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
sys.path.insert(0, str(OLD / 'review/admin'))
from enumerable_inputs import prior

NATIVE = {
    'dense': ('he_perf050_dense_micro_surface_holdout_recovery_001',
              '913ede444511e39c4aecd1f3f38d5a89b2d163aed66f72f04357fc3d622df8dd',
              'd593090e54d06444c40a10199510ef881a5ea6d22ddaed6fef1cc25e5666e1ff'),
    'sculpt': ('he_m4_yanyite_opposite_direction_product_native_001',
               'dd47f22335c8f0fcd3e6e0aa764d5d174be89b49d9e488867813135bb64fd3e6',
               '21b932f5cd028a0f4bf43fc2078b8bb3ae697f4caa7ed9e179391536fc4c5a23')
}
SETS = {
    'g01': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'clean'),
    'g02': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'away'),
    'g03': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'front'),
    'g04': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'behind'),
    'g05': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'two_offscreen_islands'),
    'g06': ('q62', 2, 'rgb_edge', 6, 6, (3, 2), 'remote_and_one_foreground_triangle'),
    'g07': ('q62', 2, 'rgb_edge', 6, 6, (3, 2), 'above_probe_limit'),
    'g08': ('q62', 0, 'same_owner_closed', 5, 6, (-2, -3), 'away'),
    'g09': ('q66', 2, 'long_baseline_pair', 6, 5, (1, 1), 'away'),
    'g10': ('q62', 1, 'fifteen', 3, 5, (1, -1), 'away'),
    'g11': ('q66', 1, 'rgb_edge', 7, 6, (-3, 1), 'hidden_front'),
    'g12': ('q62', 2, 'rgb_edge', 6, 6, (3, 2), 'close_beside'),
}

def digest(b):
    return sha256(b).hexdigest()

def plate(plane, x, y, n, name='Facade'):
    # Construct indexed, watertight-adjacent surface tiles with varying diagonals.
    corners = np.array([plane.point(x-65,y-54,0.1875),plane.point(x+65,y-54,0.1875),
                        plane.point(x-65,y+54,0.1875)])
    grid = np.linspace(0,1,n+1)
    verts = [corners[0]+u*(corners[1]-corners[0])+v*(corners[2]-corners[0]) for v in grid for u in grid]
    faces=[]
    for j in range(n):
        for i in range(n):
            a=j*(n+1)+i
            b,c,d=a+1,a+n+1,a+n+2
            faces.extend(((a,b,d),(a,d,c)) if (i+j)%2 else ((a,b,c),(b,d,c)))
    return dict(object_id=name,name=name,vertices=np.asarray(verts).tolist(),faces=[list(t) for t in faces])

def move(mesh, delta):
    return dict(mesh,vertices=(np.asarray(mesh['vertices'])+delta).tolist())

def append_mesh(a,b):
    offset=len(a['vertices'])
    a['vertices'].extend(b['vertices'])
    a['faces'].extend([[v+offset for v in f] for f in b['faces']])

def make_scene(key,spec):
    base,i,kind,h,w,offset,mode=spec
    data,truth=prior.case(key,(base,i,kind,h,w,offset))
    cap=data['capture'];pose=prior.proposed_poses(base)[i]
    plane=prior.Plane(data,pose)
    x0,y0,x1,y1=truth['holes'][0];x,y=(x0+x1)/2,(y0+y1)/2
    mesh=plate(plane,x,y,96 if mode=='above_probe_limit' else 48)
    away=np.asarray(data['rotation'])@np.array([2.625,2.375,-.375])
    if mode not in ('clean','front','hidden_front','behind','close_beside'):
        mesh=move(mesh,away)
    if mode=='behind':
        mesh=move(mesh,np.subtract(plane.point(x,y,-.75),plane.point(x,y,.1875)))
    if mode=='close_beside':
        mesh=move(mesh,np.subtract(plane.point(x+105,y+20,.1875),plane.point(x,y,.1875)))
    if mode=='two_offscreen_islands':
        append_mesh(mesh,move(plate(plane,x,y,48),-away))
    if mode=='remote_and_one_foreground_triangle':
        # One triangle in front of the opening, in the same object as the remote tiles.
        append_mesh(mesh,dict(vertices=[plane.point(x+a,y+b,.1875) for a,b in [(-31,-19),(31,-19),(0,30)]],faces=[[0,1,2]]))
    if mode!='clean':
        prior.add_object(cap,mesh,mode!='hidden_front')
    prior.rebind(data)
    truth.update(base=base,mode=mode,added_faces=0 if mode=='clean' else len(mesh['faces']))
    return data,truth

def native_case(key,asset,target_name,reference_name):
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    name,geometry_hash,wire_hash=NATIVE[asset]
    slot=HERE.parents[2]/'archive'/name/'slots/P1'
    geometry=(slot/'TERMINAL_SOURCE.json').read_bytes()
    packet=(slot/'native/WIRE/002/RESPONSE.bin').read_bytes()
    assert digest(geometry)==geometry_hash and digest(packet)==wire_hash
    rec=json.loads(geometry)
    raw=json.loads(json.loads(packet)['result']['result'].split('HUMAN_EYE_BLENDER_MCP:',1)[1])
    cap=SceneDeltaDecoder().apply(raw['result'])
    expected=rec['objects']
    by_id={o['object_id']:o for o in expected}
    shown={o['host_id']:o for o in cap['display_snapshot']['objects']}
    residual=0.
    assert len(cap['meshes'])==len(expected)==len(shown)
    for m in cap['meshes']:
        o=by_id[m['object_id']]
        assert m['name']==o['name'] and m['faces']==o['evaluated']['triangles']
        assert cap['host_identity']['object_instances'][m['object_id']]==str(o['instance_id'])
        assert shown[m['object_id']]['visible_get']==o['visible_get']
        displacement=np.abs(np.asarray(m['vertices'])-o['evaluated']['vertices_world_m'])
        residual=max(residual,float(displacement.max()))
    # The host's delta decoder uses float64 multiplication whereas the terminal snapshot uses Blender's transform.
    assert residual<1e-7,residual
    if target_name is None:
        target_name=next(r['name'] for r in expected if r['visible_get'])
    args=dict(query=dict(mode='active_observation',objects=[{'name':target_name}],
                         focus={'task_region':{'reference':{'name':reference_name},'relation':'nearest_surface'}}),
              include_image=True,response_detail='full')
    data=dict(id=key,capture=cap,arguments=args,clear_direction_world=None)
    desc=dict(asset=asset,original_terminal_sha=geometry_hash,original_native_rx_sha=wire_hash,
              objects=len(expected),faces=sum(len(m['faces']) for m in cap['meshes']),
              original_mask=rec['display_object_mask'],max_world_coordinate_difference_m=residual,
              target=target_name,reference=reference_name,altered_scene=False)
    return data,desc

def pin(where):
    folder=where/'holdout_inputs';folder.mkdir(parents=True,exist_ok=False)
    truth={};index={}
    for k in [*SETS,'r01','r02','r03']:
        if k in SETS:
            d,t=make_scene(k,SETS[k])
        else:
            asset,target,ref={'r01':('dense','S055','M4_Focal'),'r02':('dense','S034','M4_Focal'),
                              'r03':('sculpt',None,'Cube')}[k]
            d,t=native_case(k,asset,target,ref)
        raw=prior.g.canonical(d)
        (folder/(k+'.json')).write_bytes(raw)
        index[k]=dict(case=k,sha256=digest(raw));truth[k]=t
    (folder/'INDEX.json').write_bytes(prior.g.canonical(index))
    (where/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    assert len({prior.g.canonical(prior.source(k,where)['arguments']) for k in SETS})==1
    print('fixed',len(index),digest((folder/'INDEX.json').read_bytes()),flush=True)

if __name__=='__main__':
    action=sys.argv[1];site=Path(sys.argv[2]);sys.path.insert(0,str(site.resolve(strict=True)))
    if action=='pin':
        pin(HERE if len(sys.argv)==3 else Path(sys.argv[3]))
    else:
        prior.run(HERE,action,site)
