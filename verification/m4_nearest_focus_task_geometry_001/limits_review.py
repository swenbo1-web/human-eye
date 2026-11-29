"""Check the near edge of the real overhang and the separately controlled density boundaries."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from math import atan,degrees,hypot
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior,SETS
from scope_optics import subject
from scope_certificates import verify,vec
from side_controls import CASES

def diagnostic_scopes():
    rows={}
    for segment,keys in ((HERE,[*SETS,'r01','r02','r03']),(HERE/'paired_diagnostic',list(CASES))):
        for key in keys:
            d=prior.source(key,segment);pair={}
            for arm in 'AB':
                p=prior.read(segment/'holdout_runs'/arm/key/'PRODUCER.json')
                st=p['stages'].get('focus_view_direction_selection') or {}
                proof=verify(d['capture'],p)
                if arm=='A':assert proof is None
                pair[arm]=dict(scope=proof,reason=st.get('reason'),opening=(st.get('aperture') or {}).get('state'),
                               shape_proposal_faces=(st.get('aperture') or {}).get('scanned_faces'),
                               localized=p['work'].get('focus_localized_probe_samples',0),rasters=p['work']['raster_completed'])
            rows[key]=pair
    return rows

def overhang():
    case=prior.source('r02',HERE);cap=case['capture']
    sel=cap['meshes'][subject(cap,'S034')];roof=cap['meshes'][subject(cap,'M4_Far_00')]
    study=prior.read(HERE/'TRANSFER_CALIBRATION.json');row=study['source_index']
    tri=[vec(sel['vertices'][i]) for i in sel['faces'][row]]
    z=F(2);roof_rows=[i for i,t in enumerate(roof['faces']) if all(F(roof['vertices'][j][2])==z for j in t)]
    assert roof_rows==[512,513]
    verts=[[vec(roof['vertices'][j]) for j in roof['faces'][i]] for i in roof_rows]
    xy=set((x,y) for face in verts for x,y,_ in face)
    assert xy=={(F(1),F(0)),(F(2),F(0)),(F(2),F(1)),(F(1),F(1))}
    shared=set(verts[0])&set(verts[1])
    assert len(shared)==2 and len({v[0] for v in shared})==2 and len({v[1] for v in shared})==2
    h=z-tri[0][2];assert all(z-v[2]==h==F(1,8) for v in tri)
    # For this rectangle, if the three projected vertices hit its interior, convexity covers the entire target.
    by_arm={}
    for arm in 'AB':
        p=prior.read(HERE/'holdout_runs'/arm/'r02/PRODUCER.json')
        st=p['stages']['focus_view_direction_selection'];stats={}
        for name,d in st['directions_world'].items():
            x,y,w=vec(d);assert w>0
            intersections=[(a+h*x/w,b+h*y/w) for a,b,_ in tri]
            stats[name]=dict(roof_covers_source=all(1<a<2 and 0<b<1 for a,b in intersections),
                             elevation_degrees=degrees(atan(float(w)/hypot(float(x),float(y)))) if x or y else 90.)
        assert all(v['roof_covers_source'] for v in stats.values()) and len(stats)==25
        by_arm[arm]=stats
    min_x=min(x for x,_,_ in tri);max_x=max(x for x,_,_ in tri)
    full=h/(2-min_x);partial=h/(2-max_x)
    measured={slope:[study['scanned'][f'SLOPE{i}_AZ{j}']['count'] for j in range(8)] for i,slope in enumerate(['1/16','1/8','1/4','1/2','1'])}
    no_roof_all=h/(2-max_x)<1
    assert no_roof_all and full==F(4,17) and partial==F(4,15)
    assert study['scanned']['SLOPE0_AZ0']['direction']==[1.,0.,1/16]
    assert all(a+h/(F(1,16))>2 for a,b,c in tri)
    return dict(object='S034',source=row,occluder='M4_Far_00',native_roof_faces=roof_rows,vertical_gap_m=str(h),
                all_original_search_directions=by_arm,lowest_search_elevation_degrees=min(v['elevation_degrees'] for v in by_arm['B'].values()),
                full_triangle_clears_positive_x_roof_below_slope=str(full),full_clear_degrees=degrees(atan(float(full))),
                some_triangle_clears_positive_x_roof_below_slope=str(partial),some_clear_degrees=degrees(atan(float(partial))),
                oracle_rays_and_slopes=measured,oracle_qualified_views=study['reached'],
                first_qualified_direction=study['scanned'][study['first_qualifying']]['direction'],first_qualified_frame=study['actual_reference'],
                tested_search_changed_by_oracle=False)
if __name__=='__main__':
    r=dict(overhang=overhang(),scopes=diagnostic_scopes())
    prior.write(HERE/'LIMITS_REVIEW.json',r)
    print('25 search rays are blocked by the two native roof triangles;',r['overhang']['oracle_qualified_views'],'independent directions qualify.',flush=True)
