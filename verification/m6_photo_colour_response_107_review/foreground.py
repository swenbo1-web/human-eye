"""Independent 107 front occluder check, adapted from 106."""
from pathlib import Path
import json
import numpy as np
from engineering import ROOT, read, checked, pinned, proposal


def foreground():
    def value(k):
        return read(ROOT/'engineering'/k/'FORECAST.json')['value']
    first=value('b_artec_001/texture')
    extra=value('b_visibility_001/foreground')
    blocked={tuple(x['texel_top_left']) for x in extra['footprint']['retained'] if x['reason']=='foreground_inside_texel_footprint'}
    assert len(blocked)==2 and proposal(first).keys()-blocked==proposal(extra).keys()
    assert len(proposal(first))==197 and len(proposal(extra))==196
    # Project the archived foreground vertices independently onto the front triangle.
    card=read(ROOT/'fixture/PLATE_001/OUTPUT/previous_rim.json')
    checked(card['source'])
    arm=read(ROOT/'engineering/b_visibility_001/foreground/ARMED.json')['local_refine']
    assert arm['input_sha256']==card['source']['sha256'] and card['other']=='Foreground card'
    cfg=arm['skin_appearance']
    with np.load(pinned(cfg['current_native'])) as data:
        assert np.array_equal(data['world'],np.eye(4))
        assert np.array_equal(np.array(cfg['photos']['front']['camera']['world_camera'])[:3,:3],np.eye(3))
        xyz=data['points'][data['faces'][73259]].astype(float)
        uv=(data['uv'].reshape(-1,3,2)[73259]*[1,-1]+[0,1])*4096
    tri=np.array(card['other_triangles'])
    p=tri.reshape(-1,3)
    bary=np.linalg.solve(np.vstack([xyz[:,:2].T,np.ones(3)]),np.vstack([p[:,:2].T,np.ones(len(p))])).T
    assert bary.min()>0
    z=p[:,2]-bary@xyz[:,2]
    assert min(z)>0
    top=(bary@uv).reshape(-1,3,2)
    def overlap(cell,rad):
        x,y=cell
        center=np.array([x+.5,y+.5])
        edges=top-np.roll(top,1,axis=1)
        axes=np.concatenate((np.tile(np.eye(2),(len(top),1,1)),edges[:,:,::-1]*[1,-1]),axis=1)
        values=axes@(top-center).swapaxes(1,2)
        limit=rad*np.abs(axes).sum(2)
        return int(((values.max(2)>-limit)&(values.min(2)<limit)).all(1).sum())
    cells=set(proposal(first))|{tuple(v['texel_top_left']) for v in first['footprint']['retained']}
    both={c for c in cells if overlap(c,1)}
    nearest={c for c in cells if overlap(c,.5)}
    active=set(proposal(first))
    all_centers={c for c in active if overlap(c,0)}
    clipped=set(proposal(first))-set(proposal(extra))
    assert both==blocked and not all_centers and clipped=={(2297,1386)}
    assert all(proposal(first)[c]==proposal(extra)[c] for c in active-clipped)
    return dict(card_projection_inside_face=73259,front_depth_range_m=[float(min(z)),float(max(z))],
                tested_candidate_centres=len(active),blocked_centres=sorted(all_centers),
                blocked_linear=sorted(both),blocked_nearest=sorted(nearest),removed=sorted(clipped),
                remaining=len(proposal(extra)),overlap_pair_count=sum(overlap(c,1) for c in cells))


if __name__=='__main__':
    result=foreground()
    print(result)
    Path(__file__).with_name('FOREGROUND.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
