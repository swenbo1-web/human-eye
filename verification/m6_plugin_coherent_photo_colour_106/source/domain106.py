"""Post-freeze audit of the fixed sample domain. This script cannot reselect the sample."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from panel106 import *


def measure():
    frozen=read(VAULT/'FREEZE.json')
    sealed=read(check(frozen['input']))
    rule=read(check(sealed['recipe']))
    batch=read(check(rule['basis']))
    item=batch[rule['key']]['texture']
    box=batch['box' if rule['key']=='cases' else 'lee_box']
    from PIL import Image
    with Image.open(check(item['colour_source']['current']['image'])) as im:
        edge=im.width
        assert edge==im.height
    uv,tris=geometry(item,edge)
    lo=uv.min(1)
    hi=uv.max(1)
    permission=set(item['writable_faces'])-set(item['protected_faces'])
    data=[]
    for center in sealed['rows']:
        xy=center['yx'][::-1]
        c=np.array(xy,dtype=float)+.5
        pieces=[]
        for i in np.where((lo<=c+.5).all(1)&(hi>=c-.5).all(1))[0]:
            polygon=np.c_[uv[i],tris[i]*1000]
            for axis in (0,1):
                for sign in (1,-1):
                    if len(polygon): polygon=clip(polygon,axis,sign,c[axis]-sign*.5)
            if len(polygon)<3: continue
            def area(p):
                q=p-p[0]
                if q.shape[1]==2:
                    return .5*abs(np.sum(q[:-1,0]*q[1:,1]-q[:-1,1]*q[1:,0]))
                return .5*np.linalg.norm(np.cross(q[:-1],q[1:]).sum(0))
            footprint=area(polygon[:,:2])
            if footprint<1.e-10: continue
            projected={v:area(screen(view,polygon[:,2:]*.001)) for v,view in item['views'].items()}
            pieces.append(dict(face=int(i),mm2=float(area(polygon[:,2:])),texel_fraction=float(footprint),px2=projected))
        data.append(dict(xy=xy,parts=pieces))
    appearances=[e for cell in data for e in cell['parts']]
    fragments=envelopes(item,uv,tris,lo,hi,1+edge/2**20,{tuple(rec['xy']) for rec in data})
    faces={r['face'] for r in fragments}
    corners=np.array([r['views']['front'] for r in fragments])
    edge_gap=np.minimum(corners[:,0]-[box['x1'],box['y1']],[box['x2'],box['y2']]-corners[:,1]).min()
    return dict(frozen=pin(VAULT/'FREEZE.json'),integration='cell intersections with all actual UV triangles; projected area sums surface pieces before occlusion, not distinct raster pixels',
        material_area_mm2=sum(p['mm2'] for p in appearances),projection_px2={k:sum(p['px2'][k] for p in appearances) for k in VIEWS},
        max_area_multiplicity_error=max(abs(sum(p['texel_fraction'] for p in cell['parts'])-1) for cell in data),
        domain_pieces=appearances and data,source_faces=sorted(faces),outside_permission=sorted(faces-permission),
        linear_half_texels=1+edge/2**20,margin_to_front_border_px=float(edge_gap),linear_fragment_count=len(fragments),
        caution="Exact sample-centre first rays are recorded separately; full-area occlusion and candidate edit eligibility remain product and independent QA checks.")


if __name__=='__main__':
    report=measure()
    location=VAULT/'DOMAIN.json'
    if '--issue' in sys.argv: print(put(location,report))
    else:
        assert report==read(location)
        print(pin(location))
