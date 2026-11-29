"""Freeze same-shape, same-source-ordinal fixtures before the implementation chat receives the assignment."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LAST=ROOT.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
PREVIOUS=LAST/'review/admin'
sys.path.insert(0,str(PREVIOUS))
from edge_inputs import prior,make,merge
from connectivity_diagnostic import DIAG as OLD_DIAG

# yaw, tilt, front edge, lower roof surface, support design, target-owned cover, closed front, topology variant
PAIRS={
 'p01':(0,0,.734375,.08203125,'back_fin',False,False,0),
 'p02':(90,0,.625,.1015625,'side_feet',False,False,1),
 'p03':(180,0,.875,.0625,'left_and_back',False,False,2),
 'p04':(-90,0,.671875,.0732421875,'back_fin',True,False,1),
 'p05':(36,0,.796875,.09375,'side_feet',False,False,2),
 'p06':(-61,19,.640625,.078125,'back_fin',False,False,0),
 'p07':(0,0,.734375,.08203125,'back_fin',False,True,0),
 'p08':(102,-14,.671875,.0732421875,'left_and_back',True,True,1),
}
OLD_CASES=[*['d%02d'%i for i in range(1,7)],*['h%02d'%i for i in range(1,15)],'g09','r01','r02','r03','r04']

def canopy(t,style,weld,diagonal):
    left,right=t['back_edge'],t['front_edge'];w=t['half_width'];b,h=t['bottom'],t['height']
    xs=(left,-.609375,-.3125,0.,.25,right);ys=(-w,-.140625,.140625,w);zs=(b,h,h+.09375)
    nx,ny=len(xs)-1,len(ys)-1
    solid={(i,j,1) for i in range(nx) for j in range(ny)}
    if style=='back_fin':solid.update((0,j,0) for j in range(ny))
    elif style=='side_feet':solid.update({(1,0,0),(1,2,0),(4,0,0),(4,2,0)})
    elif style=='left_and_back':solid.update({(0,0,0),(0,1,0),(0,2,0),(1,2,0),(2,2,0)})
    else:raise ValueError(style)
    vertices=[];ids={}
    for k,z in enumerate(zs):
        for j,y in enumerate(ys):
            for i,x in enumerate(xs):
                for group in (0,1):
                    ids[i,j,k,group]=len(vertices);vertices.append([x,y,z])
    faces=[]
    for cell in sorted(solid,reverse=diagonal==2):
        group=int(cell[2]>0 and not weld)
        for axis in [2,0,1] if diagonal else range(3):
            u,v=(axis+1)%3,(axis+2)%3
            for side in range(2):
                adj=list(cell);adj[axis]+=1 if side else -1
                if tuple(adj) in solid:continue
                corners=[]
                for a,c in [(0,0),(1,0),(1,1),(0,1)]:
                    pos=list(cell);pos[axis]+=side;pos[u]+=a;pos[v]+=c
                    corners.append(ids[tuple(pos)+(group,)])
                ll,lr,ur,ul=corners
                two=((ll,lr,ul),(lr,ur,ul)) if (sum(cell)+axis+diagonal)%2 else ((ll,lr,ur),(ll,ur,ul))
                faces.extend([list(row if side else row[::-1]) for row in two])
    mesh=dict(object_id='J1',name='J1',vertices=vertices,faces=faces)
    return mesh

def independent(k,desc,weld):
    yaw,tilt,front,height,support,self_owned,closed,diagonal=desc
    d,t=make(k,(yaw,tilt,front,height,'closed' if closed else 'open'))
    cap=d['capture'];new=canopy(t,support,weld,diagonal)
    new['vertices']=(np.array(new['vertices'])@np.array(t['rotation']).T+t['origin']).tolist()
    old=next(m for m in cap['meshes'] if m['object_id']=='J1')
    if self_owned:
        target=next(m for m in cap['meshes'] if m['object_id']=='a');merge(target,new)
        cap['meshes'].remove(old)
        cap['display_snapshot']['objects']=[o for o in cap['display_snapshot']['objects'] if o['host_id']!='J1']
        del cap['host_identity']['object_instances']['J1']
    else:
        old['vertices'],old['faces']=new['vertices'],new['faces']
    prior.rebind(d);t.update(pair=k[:-1],welded=weld,physical_support=support,cover_owned_by_target=self_owned,
                              cover_source_rows=len(new['faces']),topology_variant=diagonal,selected_source_index=0)
    return d,t

def inputs():
    for group,desc in PAIRS.items():
        for arm in 'sw':
            k=group+arm
            yield k,*independent(k,desc,arm=='w')
    for k in OLD_CASES:
        root=OLD_DIAG if k[0]=='d' else PREVIOUS
        yield k,prior.source(k,root),prior.read(root/'TRUTH.json')[k]

def pin():
    dest=HERE/'holdout_inputs';dest.mkdir(parents=True,exist_ok=False)
    truth={};hashes={}
    for k,d,t in inputs():
        raw=prior.g.canonical(d);(dest/(k+'.json')).write_bytes(raw)
        hashes[k]=dict(case=k,sha256=sha256(raw).hexdigest());truth[k]=t
    assert len(hashes)==41
    assert len({prior.g.canonical(independent(g+'s',v,False)[0]['arguments']) for g,v in PAIRS.items()})==1
    for path,obj in [(HERE/'TRUTH.json',truth),(dest/'INDEX.json',hashes)]:path.write_bytes(prior.g.canonical(obj))
    print(len(hashes),sha256((dest/'INDEX.json').read_bytes()).hexdigest())
if __name__=='__main__':
    action=sys.argv[1];site=Path(sys.argv[2]).resolve(strict=True);sys.path.insert(0,str(site))
    if action=='pin':pin()
    else:prior.run(HERE,action,site)
