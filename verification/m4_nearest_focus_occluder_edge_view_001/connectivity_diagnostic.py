"""Diagnostic controls for optically identical, differently connected sheet-metal overhangs.
Designed after the quality holdouts, separate from the blind denominator.
"""
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import make,prior,pose
from edge_oracle import shell
from scope_optics import raster,subject

DIAG=HERE/'connectivity_diagnostic'
SPECS={'d01':(0,0,False,False),'d02':(0,0,True,False),'d03':(-61,19,False,False),
       'd04':(-61,19,True,False),'d05':(0,0,False,True),'d06':(0,0,True,True)}

def bent_cover(truth,weld):
    # Outer faces of an extruded L. The seat under the lid is solid. No triangle spans an interior cell boundary.
    l,r=truth['back_edge'],truth['front_edge'];z=truth['height'];b=truth['bottom'];w=truth['half_width']
    xs=(l-.09375,l,r);ys=(-w,w);zs=(b,z,z+.09375)
    cells={(0,0,0),(0,0,1),(1,0,1)}
    # Keep both copies of each seam vertex in *both* meshes; only the upper/lower vertex indices differ.
    corners={};vertices=[]
    for i,x in enumerate(xs):
        for j,y in enumerate(ys):
            for k,h in enumerate(zs):
                for group in (0,1):
                    corners[(i,j,k,group)]=len(vertices);vertices.append([x,y,h])
    faces=[]
    for cell in sorted(cells):
        group=int(cell[2]>0)
        for axis in range(3):
            a,c=(axis+1)%3,(axis+2)%3
            for side in range(2):
                adj=list(cell);adj[axis]+=1 if side else -1
                if tuple(adj) in cells:continue
                ids=[]
                for u,v in [(0,0),(1,0),(1,1),(0,1)]:
                    idx=list(cell);idx[axis]+=side;idx[a]+=u;idx[c]+=v
                    ids.append(corners[tuple(idx)+(0 if weld else group,)])
                ll,lr,ur,ul=ids
                for row in ((ll,lr,ur),(ll,ur,ul)):faces.append(list(row if side else row[::-1]))
    return vertices,faces

def build(k,spec):
    yaw,tilt,weld,closed=spec
    data,t=make(k,(yaw,tilt,.64,.078125,'closed' if closed else 'open'))
    cap=data['capture'];mesh=next(m for m in cap['meshes'] if m['object_id']=='J1')
    vs,mesh['faces']=bent_cover(t,weld)
    mesh['vertices']=(np.asarray(vs)@np.asarray(t['rotation']).T+t['origin']).tolist()
    cap['meshes']=[m for m in cap['meshes'] if m['object_id']!='J2']
    cap['display_snapshot']['objects']=[d for d in cap['display_snapshot']['objects'] if d['host_id']!='J2']
    del cap['host_identity']['object_instances']['J2']
    prior.rebind(data);t.update(diagnostic=True,welded=weld)
    return data,t

def fix():
    dest=DIAG/'holdout_inputs';dest.mkdir(parents=True,exist_ok=False)
    rows={};truth={}
    for k,s in SPECS.items():
        d,t=build(k,s);raw=prior.g.canonical(d)
        (dest/(k+'.json')).write_bytes(raw);truth[k]=t;rows[k]=dict(case=k,sha256=sha256(raw).hexdigest())
    (dest/'INDEX.json').write_bytes(prior.g.canonical(rows))
    (DIAG/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    print('diagnostic input SHA',sha256((dest/'INDEX.json').read_bytes()).hexdigest())

def diag_cal():
    from human_eye_plugin.source_region import prepare_region
    truth=prior.read(DIAG/'TRUTH.json');out={}
    for a,b in [('d01','d02'),('d03','d04'),('d05','d06')]:
        d0,d1=[prior.source(k,DIAG) for k in (a,b)]
        c0,c1=d0['capture'],d1['capture'];assert d0['arguments']==d1['arguments']
        assert [(m['name'],m['vertices']) for m in c0['meshes']]==[(m['name'],m['vertices']) for m in c1['meshes']]
        changed=0
        for m,n in zip(c0['meshes'],c1['meshes']):
            vertices=np.asarray(m['vertices'])
            assert np.array_equal(vertices[np.array(m['faces'])],vertices[np.array(n['faces'])])
            changed+=sum(list(u)!=list(v) for u,v in zip(m['faces'],n['faces']))
        assert changed>0
        # The welded world's triangle incidence has 2 faces for every real edge of this L-profile solid.
        from collections import Counter
        mesh=next(m for m in c1['meshes'] if m['object_id']=='J1')
        inc=Counter(tuple(sorted((u,v))) for face in mesh['faces'] for u,v in zip(face,face[1:]+face[:1]))
        assert set(inc.values())=={2}
        t=truth[a];rot=np.array(t['rotation']);ds=[('clear',rot@np.array([1.,0.,.055])),('closed_side',rot@np.array([-1.,0.,.055])),('top',rot[:,2])]
        cams=prepare_region(c0,{'region':{'object':{'name':t['target']},'source_triangle_indices':[0]}},
                           _camera_directions=[(n,d.tolist()) for n,d in ds])
        profiles={}
        for p in cams.cameras['views']:
            o,s,z,_=raster(c0,p);p1,s1,z1,_=raster(c1,p)
            assert np.array_equal(o,p1) and np.array_equal(s,s1) and np.array_equal(z,z1)
            profiles[p['name']]=int(((o==subject(c0,t['target']))&(s==0)).sum())
        assert shell(c0,t)['fully_closed']==shell(c1,truth[b])['fully_closed']==t['closed']
        assert (profiles['clear']>=16)==(not t['closed'])
        out[a+'_'+b]=dict(shape_only_vertex_indices_change=changed,connected_manifold_edges=len(inc),
                           independent_masks=profiles,identical_depth=True,identical_owner_and_source=True,closed=t['closed'])
    prior.write(DIAG/'CALIBRATED.json',out);print(out)

def check(arm):
    import json
    from edge_review import score_one
    from edge_certificate import proof
    out={}
    for k,t in prior.read(DIAG/'TRUTH.json').items():
        d=prior.source(k,DIAG);p=DIAG/'holdout_runs'/arm/k
        prod=prior.read(p/'PRODUCER.json');tx,rx=prior.read(p/'REQUEST.json'),prior.read(p/'RESPONSE.json')
        assert tx['params']['arguments']==d['arguments'] and tx['id']==rx['id'] and not rx['result'].get('isError')
        blocks=rx['result']['content'];out[k]=score_one(d,t,prod,json.loads(blocks[0]['text']),blocks)
        out[k]['edge_proof']=proof(d['capture'],prod)
        print(k,out[k]['status'],out[k]['optic']['selected'],flush=True)
    prior.write(DIAG/(arm+'_REVIEW.json'),out)

if __name__=='__main__':
    op=sys.argv[1];site=Path(sys.argv[2]).resolve(strict=True);sys.path.insert(0,str(site))
    if op=='pin':fix()
    elif op=='CAL':diag_cal()
    elif op.startswith('check'):check(op[-1])
    else:prior.run(DIAG,op,site)
