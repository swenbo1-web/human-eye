"""Recheck the actual issued Artec files, private colour mask, and prior shared camera/light data."""
import json
from pathlib import Path
import sys
import time
from PIL import Image
import numpy as np
from prepare102 import RAW, LEGACY, dump, pin, sha


def checked(item):
    p=Path(item['path'])
    assert pin(p)==item
    return p


def read(path):
    return json.loads(path.read_bytes())


def rgb(path,w):
    with Image.open(checked(path)) as src:
        assert src.format=='PNG' and src.mode=='RGB' and src.size==(w,w)
        return np.array(src)


def check(root):
    start=time.perf_counter_ns()
    cfg=read(root/'origin/REGISTRATION.json')
    primary=root/'primary_001'
    controls=root/'controls_001'
    previous=read(root.parents[1]/'M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/engineering/inputs/PUBLIC.json')['cases']['texture']
    assert checked(cfg['previous_helpers'])==LEGACY
    for key in ('scene','points','source_ply','public_texture','license'):
        checked(cfg[key])
    atlas=read(primary/'ATLAS.json')
    original=rgb(atlas['original'],4096)
    current=rgb(atlas['current'],4096)
    assert sha(original.tobytes())==atlas['original_rgb_sha']=='20f30c0c8123dfee940e13af5e73fc15b98cecefef1e1cbdcfbc396263ea7025'
    assert sha(current.tobytes())==atlas['current_rgb_sha']
    yy,xx=np.where(np.any(original!=current,axis=2))
    assert len(yy)==197 and np.all((xx-2305)**2+(yy-1386)**2<=64)
    r,g,b=original[yy,xx].astype(int).T
    expect=np.column_stack([np.where(r<=207,r+48,r-48),np.where(g>=36,g-36,g+36),b])
    assert np.array_equal(expect,current[yy,xx])
    assert set(zip(xx,yy))==set(map(tuple,read(primary/'private/DAMAGE.json')['top_left_ij']))
    cases=read(primary/'PUBLIC.json')['cases']|read(controls/'PUBLIC.json')['cases']
    assert set(cases)=={'healthy','texture','shared','foreground','wrong_uv'}
    stats={}
    with np.load(checked(cfg['points']),allow_pickle=False) as src:
        for name,entry in cases.items():
            lo=time.perf_counter_ns()
            file=checked(entry['blend'])
            assert entry['studio']['sha256']==previous['studio']['sha256']
            assert checked(entry['studio']).read_bytes()==checked(previous['studio']).read_bytes()
            assert set(entry['writable_faces'])==set(cfg['permission']) and entry['protected_faces']==cfg['protected_ring']
            assert not set(entry['writable_faces'])&set(entry['protected_faces'])
            assert entry['colour_source']['current']['image']==atlas['original' if name=='healthy' else 'current']
            assert entry['colour_source']['reference']['image']==atlas['original']
            with np.load(checked(entry['native']),allow_pickle=False) as archive:
                for k,v in entry['native_signatures'].items():
                    assert sha(archive[k].tobytes())==v
                assert np.array_equal(archive["faces"],src["faces"])
                diff=np.where(np.any(archive["uv"].reshape(-1,3,2)!=src["uv"],axis=(1,2)))[0].tolist()
                assert diff==([73260] if name=='wrong_uv' else [])
                world=archive['points']@archive['world'][:3,:3].T+archive['world'][:3,3]
                delta=float(np.max(np.linalg.norm(world-src['world'],axis=1)))
                assert delta<2.e-8
            photo={}
            for view,details in entry['views'].items():
                for key in ('world_camera','scale','full_resolution','crop'):
                    assert details[key]==previous["views"][view][key]==cfg["views"][view][key]
                plate=rgb(details['file'],1440)
                photo[view]=dict(file=details['file'],rgb8=sha(plate.tobytes()),render_ns=details["elapsed_ns"])
            stats[name]=dict(scene=entry['blend'],actual_native=entry['native'],uv_difference_faces=diff,
                             max_registered_world_delta_m=delta,ctime=read(file.parent/'TIMING.json'),
                             photographs=photo,source_recheck_ns=time.perf_counter_ns()-lo)
    return dict(origin=pin(root/'origin/REGISTRATION.json'),atlas=pin(primary/'ATLAS.json'),
                active_inputs=pin(primary/'PUBLIC.json'),control_inputs=pin(controls/'PUBLIC.json'),
                changed_texels=len(yy),views_same_as_101=True,studio_verified=previous['studio'],
                native_coverage=cfg['calibration'],protected_ring=len(cfg['protected_ring']),writable=len(cfg['permission']),
                primary_exit=read(primary/'primary_process/EXIT.json'),controls_exit=read(controls/'process/EXIT.json'),
                cases=stats,total_recheck_ns=time.perf_counter_ns()-start)


if __name__=='__main__':
    result=check(RAW)
    if len(sys.argv)==2 and sys.argv[1]=='--issue':
        print(dump(RAW/'SOURCE_AUDIT.json',result))
    else:
        print(result['native_coverage'])
