"""Prepare three representation-invariance checks for the same disclosed physical scenes.
Only the independent reviewer opens the derived inputs until the product and field captures are sealed.
"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import random
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parents[2]/'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
sys.path.insert(0,str(PREVIOUS/'review/admin'))
from outline_counterfactual import source_data, INDICES
from contour_review import prior, read, raster, CROSS
from aperture_review import CAL

def rename(value, names):
    if isinstance(value,dict):
        return {k:rename(v,names) for k,v in value.items()}
    if isinstance(value,list):
        return [rename(v,names) for v in value]
    if isinstance(value,str):
        return names.get(value,value)
    return value

def prepare():
    folder=HERE/'holdout_inputs'
    folder.mkdir(parents=True,exist_ok=False)
    sources=source_data()
    index,truth={},{}
    for i,(k,label) in enumerate([('order01','w01'),('order02','hole_open'),('order03','closed_self')]):
        actual=deepcopy(sources[label])
        old=actual['capture']
        names={m['name']:'Part '+sha256((k+'/'+str(j)).encode()).hexdigest()[:10] for j,m in enumerate(old['meshes'])}
        data=rename(actual,names)
        cap=data['capture']
        data.update(id=k,clear_direction_world=None)
        oi,lo,hi=INDICES[label]
        mesh=cap['meshes'][oi]
        assert hi==len(mesh['faces'])
        rr=list(mesh['faces'][lo:hi])
        random.Random(47003+i).shuffle(rr)
        mesh['faces'][lo:hi]=rr
        for m in cap['meshes']:
            count=len(m['vertices'])
            m['vertices'].reverse()
            for field in ('faces','edges'):
                if field in m:
                    m[field]=[[count-1-v for v in face] for face in m[field]]
        for j,(a,b) in enumerate(zip(old['meshes'],cap['meshes'],strict=True)):
            def coords(m,faces):
                return [tuple(tuple(m['vertices'][x]) for x in f) for f in faces]
            before=coords(a,a['faces'])
            after=coords(b,b['faces'])
            if j==oi:
                assert before[:lo]==after[:lo] and sorted(before[lo:hi])==sorted(after[lo:hi])
            else:assert before==after
        prior.rebind(data)
        raw=prior.g.canonical(data)
        (folder/(k+'.json')).write_bytes(raw)
        index[k]=dict(case=k,sha256=sha256(raw).hexdigest())
        pose=read(CAL/'RESULT.json')['exact_shared_camera'] if label!='w01' else read(CROSS/'qualified/holdout_runs/B/u02w/PRODUCER.json')['frames'][0]['pose']
        owner,source,z,_=raster(cap,pose)
        target_name=data['arguments']['query']['objects'][0]['name']
        target,=[j for j,m in enumerate(cap['meshes']) if m['name']==target_name]
        old_o,old_row,old_z,_=raster(old,pose)
        selected=(owner==target)&(source==0)
        assert np.array_equal(selected,(old_o==target)&(old_row==0)) and np.array_equal(z[selected],old_z[selected])
        refs=actual['arguments']['query']['focus']['task_region']['reference']
        assert list(refs)==['name'] and (not data['clear_direction_world'])
        truth[k]=dict(physical_source=label,closed=(label=='closed_self'),source_triangle=0,matching_pixels=int(selected.sum()),
                      target_name=target_name,reference_name=names[refs['name']],same_geometry=True,same_target_mask=True)
    prior.write(folder/'INDEX.json',index)
    prior.write(HERE/'TRUTH.json',truth)

def score(arm):
    values={}
    for key,v in read(HERE/'TRUTH.json').items():
        data=prior.source(key,HERE)
        cap=data['capture']
        dest=HERE/'holdout_runs'/arm/key
        tx,rx,p=(read(dest/s) for s in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
        assert tx['params']['arguments']==data['arguments'] and not rx['result'].get('isError')
        focus=p['facts']['focus'];row=focus['primary_source_triangle_index'];frame,=p['frames']
        assert row==0 and focus['reference']['object_name']==v['reference_name']
        assert focus['object']['object_name']==v['target_name']
        owner,source,_,_=raster(cap,frame['pose'])
        m=(owner==focus['object']['object_index'])&(source==row)
        sample=focus['sample']
        assert int(m.sum())==sample['primary_surface_pixels'] and focus['complete_surface_visibility']=='unknown'
        if p['status']=='complete':
            pixel=sample['sampled_pixel'];assert m[pixel['row'],pixel['column']] and not v['closed']
        reqhash={s:sha256((dest/s).read_bytes()).hexdigest() for s in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        values[key]=dict(actual=int(m.sum()),accessible_at_fixed_view=v['matching_pixels'],closed=v['closed'],status=p['status'],bindings=reqhash,
                         frames=len(p['constructed_frames']))
    prior.write(HERE/(arm+'_RESULT.json'),values)
    print([(k,x['actual'],x['accessible_at_fixed_view']) for k,x in values.items()])

if __name__=='__main__':
    action=sys.argv[1]
    if action=='prepare':prepare()
    elif action=='score':score(sys.argv[2])
    else:prior.run(HERE,action,Path(sys.argv[2]))
