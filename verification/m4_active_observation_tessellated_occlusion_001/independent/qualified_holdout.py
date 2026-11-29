"""Construct a bounded blind transfer using task geometry. Match real public baseline and a separately rasterized optical truth."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
DENSE=ROOT.parent/'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
sys.path.insert(0,str(DENSE/'review/admin'))
from dense_checks import PREVIOUS,prior,read,sha,raster,patch_review
QUAL=PREVIOUS/'qualified'
HERE=HERE/'qualified'
SPECS={'w01':('u02w','oblique','target'), 'w02':('u01w','window','external'), 'w03':('u03w','oblique','cover'), 'w04':('q02w','oblique','hidden')}

def grid(mode,filled=False):
    n=32;verts=[]
    for i in range(n+1):
        for j in range(n+1):
            if mode=='window':point=[.75,-.3125+i/32,.3125+j/32]
            else:point=[-2.625+i/32,1.5+j/32,2.5+i/128+j/64]
            verts.append(point)
    def vert(i,j):return i*(n+1)+j
    faces=[]
    for i in range(n):
        for j in range(n):
            if mode=='window' and not filled and 13<=i<21 and 12<=j<18:continue
            a,b,c,d=vert(i,j),vert(i+1,j),vert(i,j+1),vert(i+1,j+1)
            faces.extend(([a,b,d],[a,d,c]) if (i+j)%2 else ([a,b,c],[b,d,c]))
    return dict(vertices=verts,faces=faces,name='Part 507',object_id='eval_solid_31')

def create():
    folder=HERE/'holdout_inputs';folder.mkdir(parents=True,exist_ok=False)
    hints={};idx={};oldtruth=read(QUAL/'TRUTH.json')
    for k,(parent,mode,role) in SPECS.items():
        case=prior.source(parent,QUAL);case['id']=k;cap=case['capture']
        old=read(QUAL/'holdout_runs/B'/parent/'PRODUCER.json');extra=grid(mode)
        if role in ('external','hidden'):
            prior.add_object(cap,extra,role!='hidden')
            ids=cap['host_identity']['object_instances'];used={v for key,v in ids.items() if key!=extra['object_id']}
            new=next(str(i) for i in range(1,len(ids)+8) if str(i) not in used)
            ids[extra['object_id']]=new;cap['display_snapshot']['objects'][-1]['instance_id']=new
        else:
            selected=old['facts']['focus']['object']['object_index'] if role=='target' else old['focus_occluder_edge']['frame_points'][0]['owner_object_index']
            m=cap['meshes'][selected];offset=len(m['vertices'])
            m['vertices'].extend(extra['vertices']);m['faces'].extend([[offset+v for v in row]for row in extra['faces']])
        prior.rebind(case);ids=cap['host_identity']['object_instances'];assert len(ids)==len(set(ids.values()))
        assert all(ids[r['host_id']]==r['instance_id'] for r in cap['display_snapshot']['objects'])
        path=folder/(k+'.json');path.write_bytes(prior.g.canonical(case));idx[k]=dict(case=k,sha256=sha(path))
        hints[k]=oldtruth[parent]
    prior.write(folder/'INDEX.json',idx);prior.write(HERE/'TRUTH.json',hints)
def optics():
    table={}
    for k,(parent,mode,role) in SPECS.items():
        cap=prior.source(k,HERE)['capture'];base=prior.source(parent,QUAL)['capture']
        p=read(QUAL/'holdout_runs/B'/parent/'PRODUCER.json');pose=p['frames'][0]['pose'];idx=p['facts']['focus']['object']['object_index']
        owner,source,z,_=raster(cap,pose);orig,osrc,oz,_=raster(base,pose)
        mask=(owner==idx)&(source==0);old=(orig==idx)&(osrc==0);assert not np.any(mask&~old) and np.array_equal(z[mask],oz[mask])
        record=table[k]=dict(parent=parent,mode=mode,role=role,selected=int(mask.sum()),original_selected=int(old.sum()),closed=read(HERE/'TRUTH.json')[k]['closed'])
        if mode=='window':
            closed=deepcopy(cap);closed['meshes'][-1]['faces']=grid(mode,True)['faces'];fo,fs,fz,_=raster(closed,pose)
            mfill=(fo==idx)&(fs==0)
            record['same_pose_filled_target_pixels']=int(mfill.sum())
            record['additional_strict_foreground_pixels']=int((mask&(fo==len(cap['meshes'])-1)&(fz<z)).sum())
        if role=='hidden':assert np.array_equal(mask,old)
    prior.write(HERE/'OPTICS.json',table);print(table,flush=True)
def admission():
    table=read(HERE/'OPTICS.json');out={}
    for k in table:
        d=HERE/'holdout_runs/A'/k;data=prior.source(k,HERE)
        prod,tx,rx=[read(d/s) for s in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        r=patch_review.score(data,read(HERE/'TRUTH.json')[k],prod,tx,rx)
        out[k]=dict(status=r['status'],pixels=r['optic']['selected'],known_view_pixels=table[k]['selected'],closed=table[k]['closed'],stage=(prod.get('focus_occluder_edge') or {}).get('cross_plane',{}).get('state'),bindings={s:sha(d/s) for s in ('REQUEST.json','RESPONSE.json','PRODUCER.json')})
    assert all(v['closed']==(v['known_view_pixels']==0) for v in out.values())
    assert table['w02']['selected']>=16 and table['w02']['same_pose_filled_target_pixels']==0 and table['w02']['additional_strict_foreground_pixels']==table['w02']['selected']
    prior.write(HERE/'BASELINE.json',out);print([(k,v['pixels'],v['known_view_pixels'],v['stage']) for k,v in out.items()],flush=True)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='freeze':create();optics()
    elif mode=='admit':admission()
    else:prior.run(HERE,mode,Path(sys.argv[2]))
