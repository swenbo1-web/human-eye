"""Diagnostic matched transformations of the previously known e13 opening, separate from blind cases."""
from copy import deepcopy
from pathlib import Path
import sys

import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior, make_scene, move, digest
from scope_review import examine
from scope_optics import raster,subject,nearest
from enumerable_inputs import PREVIOUS

OLD=HERE.parents[2]/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/review/admin'
SPEC=('q62',2,'rgb_edge',7,5,(1,-2))
CASES={'z00':'clean','z01':'away','z02':'peripheral_front','z03':'front','z04':'above_probe_limit','z05':'behind'}
def pin(root):
    folder=root/'holdout_inputs';folder.mkdir(parents=True,exist_ok=False)
    idx={};truth={}
    for key,mode in CASES.items():
        d,t=make_scene(key,(*SPEC,'away' if mode=='peripheral_front' else mode))
        pristine=prior.source('e13',OLD)
        base=len(pristine['capture']['meshes'])
        assert d['capture']['meshes'][:base]==pristine['capture']['meshes']
        if mode=='peripheral_front':
            meshes=d['capture']['meshes'];meshes[-1]=move(meshes[-1],np.asarray(d['rotation'])[:,2])
            prior.rebind(d)
        t.update(mode=mode,diagnostic_after_baseline=True)
        raw=prior.g.canonical(d);(folder/(key+'.json')).write_bytes(raw)
        idx[key]=dict(case=key,sha256=digest(raw));truth[key]=t
    (folder/'INDEX.json').write_bytes(prior.g.canonical(idx));(root/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    print('matched e13 diagnostic',digest((folder/'INDEX.json').read_bytes()),flush=True)
def truth(root):
    rows={};poses=prior.proposed_poses('q62')
    for key in CASES:
        d=prior.source(key,root);cap=d['capture'];s=subject(cap,'Piece');raw=[]
        for pose in poses:
            o,si,z,_=raster(cap,pose)
            raw.append(int(((o==s)&(si==0)).sum()))
        rows[key]=raw
    assert rows['z00']==rows['z01']==rows['z02']==rows['z04']==rows['z05']
    assert max(rows['z03'])<16
    prior.write(root/'CALIBRATED.json',rows);print(rows,flush=True)
def inspect(root,arm):
    rows={}
    for key in CASES:
        d=prior.source(key,root);dest=root/'holdout_runs'/arm/key
        tx=prior.read(dest/'REQUEST.json');rx=prior.read(dest/'RESPONSE.json')
        assert not rx['result'].get('isError') and rx['id']==tx['id'] and tx['params']['arguments']==d['arguments']
        blocks=rx['result']['content'];import json
        rows[key]=examine(d,prior.read(dest/'PRODUCER.json'),json.loads(blocks[0]['text']),blocks)
    prior.write(root/(arm+'_REVIEW.json'),rows)
    print(arm,[(k,v['status'],v.get('optic',{}).get('selected')) for k,v in rows.items()],flush=True)
if __name__=='__main__':
    root=HERE/'paired_diagnostic'
    mode=sys.argv[1]
    if mode=='pin':pin(root)
    elif mode=='truth':truth(root)
    elif mode.startswith('check-'):inspect(root,mode[-1])
    else:prior.run(root,mode,Path(sys.argv[2]))
