"""Freeze optical controls before sending the implementation assignment. The evaluation cameras stay outside the product arguments."""
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'/'review/admin'
sys.path.insert(0,str(PREVIOUS))
from patch_inputs import independent,prior
from edge_inputs import plate

# yaw, tilt, opening extent, roof underside, support, owner, front closed, face order, external sill height fraction
GROUPS={
    'q01':(32,0,.7578125,.10546875,'side_feet',False,False,1,None),
    'q02':(46,-8,.8359375,.08984375,'back_fin',False,False,2,None),
    'q03':(136,13,.6875,.1015625,'left_and_back',True,False,0,None),
    'q04':(-47,9,.828125,.09375,'side_feet',False,False,1,.26),
    'q05':(143,-12,.7109375,.109375,'back_fin',False,False,2,.40),
    'q06':(-129,4,.7265625,.06640625,'left_and_back',False,False,0,0.),
    'q07':(38,0,.78125,.09375,'side_feet',False,True,2,None),
    'q08':(-136,11,.71875,.078125,'back_fin',True,True,1,None),
}
def make_case(k,spec,weld):
    yaw,tilt,edge,height,support,own,closed,order,sill=spec
    data,t=independent(k,spec[:8],weld)
    t['external_sill_height_fraction']=sill
    cap=data['capture'];q=np.array(t['rotation']);origin=np.array(t['origin'])
    # A low, separate sill requires a steeper sight line, whereas a narrower roof clearance requires a shallower one.
    if sill is not None:
        w=t['half_width']
        b=plate('Sill',(edge+1/32,-w,t['bottom']),(edge+1/16,w,height*sill),1)
        b['vertices']=(np.array(b['vertices'])@q.T+origin).tolist()
        prior.add_object(cap,b,True)
    # Keep the same public task across each pair. Arbitrary identifiers and assembly order may carry no opening hint.
    ids={m['object_id']:'node'+str(212+39*i) for i,m in enumerate(cap['meshes'])}
    perm=[1,4,3,0,6,2,5,7,8][:len(ids)]
    perm=list(dict.fromkeys([i for i in perm if i<len(ids)]+list(range(len(ids)))))
    old_names=[m['name'] for m in cap['meshes']]
    cap['host_identity']['object_instances']={ids[k]:v for k,v in cap['host_identity']['object_instances'].items()}
    roles={}
    for mesh,old_name in zip(cap['meshes'],old_names,strict=True):
        mesh['object_id']=ids[mesh['object_id']]
        mesh['name']='Item '+mesh['object_id'][4:]
        roles[old_name]=mesh['name']
    for obj in cap['display_snapshot']['objects']:
        obj['host_id']=ids[obj['host_id']]
    cap['meshes']=[cap['meshes'][i] for i in perm]
    cap['display_snapshot']['objects']=[cap['display_snapshot']['objects'][i] for i in perm]
    t['target'],t['reference']=roles[t['target']],roles[t['reference']]
    t['role_map']=roles
    args=data['arguments']['query'];args['objects']=[{'name':t['target']}]
    args['focus']['task_region']['reference']={'name':t['reference']}
    prior.rebind(data)
    return data,t

def inputs():
    for group,spec in GROUPS.items():
        for suffix in 'sw':
            k=group+suffix
            yield k,*make_case(k,spec,suffix=='w')
    prior_truth=prior.read(PREVIOUS/'TRUTH.json')
    for k in prior.read(PREVIOUS/'holdout_inputs/INDEX.json'):
        yield k,prior.source(k,PREVIOUS),prior_truth[k]

def freeze():
    files=HERE/'holdout_inputs';files.mkdir(parents=True,exist_ok=False)
    meta,truth={},{}
    for k,data,t in inputs():
        b=prior.g.canonical(data);(files/(k+'.json')).write_bytes(b)
        meta[k]=dict(case=k,sha256=sha256(b).hexdigest());truth[k]=t
    assert len(meta)==57
    assert len({prior.g.canonical(t[1]['arguments']) for t in inputs() if t[0].startswith('q')})==1
    for p,v in [(files/'INDEX.json',meta),(HERE/'TRUTH.json',truth)]:p.write_bytes(prior.g.canonical(v))
    print(len(meta),sha256((files/'INDEX.json').read_bytes()).hexdigest())

if __name__=='__main__':
    if sys.argv[1]=='freeze':
        freeze()
    else:
        prior.run(HERE,sys.argv[1],Path(sys.argv[2]))
