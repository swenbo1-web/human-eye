"""Rebuild the two corresponding image observations from each proposed material point."""
from pathlib import Path
import json
import numpy as np
from engineering import pinned, OLD, ROOT, read
from effects import source, rgb, KEYS, PRIOR, SIX


def sample(picture, xy):
    j=np.floor(xy-.5).astype(int)
    u,v=(xy-.5-j).T
    x,y=j.T
    assert j.min()>=0 and (j+1<picture.shape[:2][::-1]).all()
    return sum(picture[y+i,x+k]*((v if i else 1-v)*(u if k else 1-u))[:,None] for i in (0,1) for k in (0,1))


def data(label, observations=None):
    path=ROOT/'engineering'/('b_'+label+'_001')/'texture'
    a,_=source(label)
    cfg=read(path/'ARMED.json')['local_refine']['skin_appearance']
    texture={'fresh':ROOT/'vault/INPUT.png','new':SIX/'vault/INPUT.png','holdout':PRIOR/'vault/INPUT.png'}.get(
        label,OLD/'source/primary_001'/label/'texture/TEXTURE.png')
    image=rgb(pinned(dict(path=str(texture),sha256=cfg['current_texture_sha256'])))
    h,w=image.shape[:2]
    rows=a['footprint']['proposed']
    uv_keys=np.array([i['texel_top_left'] for i in rows])
    core=np.array([not i['hops'] for i in rows])
    idx={tuple(x):i for i,x in enumerate(uv_keys)}
    outer=np.flatnonzero(~core)
    parents=[idx[tuple(rows[i]['from_top_left'])] for i in outer]
    colours=image[uv_keys[:,1],uv_keys[:,0]].astype('i2')
    assert len(idx)==len(rows)
    with np.load(pinned(cfg['current_native'])) as m:
        uv=m['uv'].reshape(-1,3,2).astype(float)*[w,-h]+[0,h]
        world=m['world']
        assert m['texel_interpolation'].item()=='Linear'
        xyz=m['points'].astype(float)@world[:3,:3].T+world[:3,3]
        point=np.zeros((len(rows),3))
        hits=np.zeros(len(rows),int)
        if observations is not None:
            derivatives=np.zeros((len(rows),2,3))
        for f in cfg['writable_polygons']:
            tri=uv[f]
            basis=(tri[1:]-tri[0])
            if abs(np.linalg.det(basis))<1e-10:
                continue
            coord=(uv_keys+.5-tri[0])@np.linalg.inv(basis)
            bary=np.c_[1-coord.sum(1),coord]
            valid=np.flatnonzero(bary.min(1)>1e-8)
            assert all(f in rows[j]['native_faces'] for j in valid)
            point[valid]=bary[valid]@xyz[m['faces'][f]]
            if observations is not None and len(valid):
                corners=xyz[m['faces'][f]]
                derivatives[valid]=np.linalg.solve(basis,corners[1:]-corners[0])
            hits[valid]+=1
    assert (hits==1).all()
    differences=[]
    for role in ('front','oblique'):
        photo=cfg['photos'][role]
        ref=cfg['reference']['photos'][role]
        camera=photo['camera']
        assert camera==ref['camera']
        mat=np.array(camera['world_camera'])
        local=(point-mat[:3,3])@mat[:3,:3]
        assert local[:,2].max()<0
        size=np.array(camera['full_resolution'])
        xy=local[:,:2]*[1,-1]*(size[0]/camera['scale'])+.5*size
        if role=='front':
            box=a['surround_reference']['selected_photo_box']
            assert (xy>=[box['x1'],box['y1']]).all() and (xy<[box['x2'],box['y2']]).all()
        then=sample(rgb(pinned(ref['file'])),xy)
        now=sample(rgb(pinned(photo['file'])),xy)
        differences.append(then-now)
        if observations is not None:
            jac=(derivatives@mat[:3,:2])*[1,-1]*(size[0]/camera['scale'])
            observations.append((xy,now,then,np.abs(np.linalg.det(jac))))
    component,=a['footprint']['coherent_support']['components']
    return component, np.stack(differences,axis=1),core,colours,outer,parents


def project(stuff,direction):
    group,signal,seed,current,rim,parents=stuff
    v=np.array(direction)
    assert (v!=0).any()
    response=signal@v
    scales=np.median(response[seed],axis=0)
    signs=signal[:,:,v!=0]*v[v!=0]
    ratios=response/scales
    margin=np.abs((current[rim]-current[parents])@v)/(v@v)
    within=(current+v>=0)&(current+v<=255)
    return dict(vector=v.tolist(),members=len(seed),seeds=int(seed.sum()),median=scales.tolist(),
                minimum_fraction=ratios.min(0).tolist(),minimum_signed_component=float(signs.min()),
                largest_adjacent_projection_ratio=float(margin.max(initial=0)),
                below_quarter=int((ratios.min(1)<.25).sum()),sign_conflicts=int((signs<=0).any((1,2)).sum()),
                outside_gamut=int((~within).any(1).sum()),edge_failures=int((margin>1).sum()))


if __name__=='__main__':
    audit={}
    for k in KEYS:
        info=data(k)
        group=info[0]
        v=project(info,group['step_rgb'])
        v['median_error']=float(np.max(np.abs(np.array(v['median'])-group['median_projection'])))
        print(k,v["members"],v["median_error"])
        assert v['median_error']<1e-6 and all(v[t]==0 for t in ('below_quarter','sign_conflicts','outside_gamut','edge_failures'))
        a,_=source(k)
        prior=a['surround_reference'].get('uniform_half',{})
        if prior.get('kept_channel') is not None:
            assert k=='new' and prior['kept_channel']=='G'
            v['recheck']=z=project(info,group['effective_step_rgb'])
            note=prior['direction_check']
            assert all(z[t]==0 for t in ('below_quarter','sign_conflicts','outside_gamut','edge_failures'))
            assert np.allclose(z['minimum_fraction'],note['minimum_projection_ratio'],rtol=0,atol=1e-12)
            assert abs(z['largest_adjacent_projection_ratio']-note['maximum_edge_ratio'])<1e-12
        audit[k]=v
    Path(__file__).with_name('SIGNALS.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf8',newline='\n')
