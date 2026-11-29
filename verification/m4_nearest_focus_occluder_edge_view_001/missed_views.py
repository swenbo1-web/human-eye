"""Locate the failures of the measured candidate using only its delivered records and the frozen independent physical openings."""
import math
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior
from scope_optics import subject,raster

def run():
    from human_eye_plugin.source_region import prepare_region
    read=prior.read;cal=read(HERE/'CALIBRATED.json');truth=read(HERE/'TRUTH.json')
    score=read(HERE/'B_REVIEW.json');audit=read(HERE/'EDGE_AUDIT.json')['cases']
    bad=[k for k,v in cal.items() if v['reach'] and score[k]['status']!='complete']
    out={}
    for k in bad:
        d=prior.source(k,HERE);cap=d['capture'];p=read(HERE/'holdout_runs/B'/k/'PRODUCER.json')
        t=truth[k];rot=np.asarray(t['rotation']);s=p['focus_occluder_edge'];rows={}
        for name,c in s['candidates'].items():
            comp=s['components'][c['component_index']];mesh=cap['meshes'][comp['object_index']]
            xyz=np.array(mesh['vertices'])[c['edge_vertex_indices']];delta=(xyz[1]-xyz[0])@rot
            u=np.asarray(c['pose']['target_to_eye_unit'])@rot
            rows[name]=dict(projected_edge_length_m=float(np.linalg.norm(delta[:2])),physical_length_m=float(np.linalg.norm(delta)),
                            bearing_local_deg=math.degrees(math.atan2(u[1],u[0])),pitch_local_deg=math.degrees(math.asin(u[2])),
                            measured_source_pixels=audit[k]['certificate']['candidates'][name]['full_scene_source_pixels'])
        # This one direction explicitly uses the independently pinned opening. It diagnoses which failure is
        # already explained by the outer lip of the top plate. It is not used by either product arm.
        vs=np.array(t['source_vertices_local']);margin=t['front_edge']-vs[:,0].min()+np.ptp(vs[:,0])
        direction=rot@np.array([1.,0.,t['height']/margin])
        pose,=prepare_region(cap,{'region':{'object':{'name':t['target']},'source_triangle_indices':[0]}},
                         _camera_directions=[('REFERENCE_ONLY',direction.tolist())]).cameras['views']
        owner,face,depth,_=raster(cap,pose);oi=subject(cap,t['target'])
        n=int(np.sum((owner==oi)&(face==0)))
        out[k]=dict(case=k,candidate_source_pixels=score[k]['optic']['selected'],calibrated_source_pixels=cal[k]['calibrated']['selected'],
                    candidate_front_components=[{'owner':cap['meshes'][x['object_index']]['name'],'state':x['state']} for x in s['components']],
                    tried=rows,reference_top_plate_positive_opening_pixels=n,diagnostic_view_count=1)
    prior.write(HERE/'MISSED_VIEWS.json',out)
    for k,row in out.items():print(k,row['candidate_front_components'],row['reference_top_plate_positive_opening_pixels'])
if __name__=='__main__':
    sys.path.insert(0,str(HERE.parents[1]/'install/candidate-site'));run()
