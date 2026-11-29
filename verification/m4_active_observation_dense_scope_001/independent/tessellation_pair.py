"""Change only the flat plate triangulation in the remaining independent miss. Keep every vertex on the same finite rectangle."""
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from dense_checks import prior,patch_review,raster,checked_probes,PREVIOUS,read,sha
from density_boundary import panel
OUT=HERE/'coplanar_comparison'
def build():
    loc=OUT/'holdout_inputs';loc.mkdir(parents=True,exist_ok=False)
    truth=read(HERE/'TRUTH.json')['v04'];idx={};hints={}
    original=prior.source('v04',HERE)['capture']['meshes'][-1]
    for k,num in [('coarse',2),('within',375),('over',376)]:
        case=prior.source('v04',HERE);case['id']=k;mesh=case['capture']['meshes'][-1];p=panel(num)
        mesh['vertices']=[[x+.5,y-.25,z+4] for x,y,z in p['vertices']];mesh['faces']=p['faces']
        for a in range(3):
            assert (min(v[a] for v in mesh['vertices']),max(v[a] for v in mesh['vertices']))==(min(v[a] for v in original['vertices']),max(v[a] for v in original['vertices']))
        prior.rebind(case);f=loc/(k+'.json');f.write_bytes(prior.g.canonical(case))
        idx[k]=dict(case=k,sha256=sha(f));hints[k]=truth
    prior.write(loc/'INDEX.json',idx);prior.write(OUT/'TRUTH.json',hints)
def score():
    old=read(PREVIOUS/'qualified/holdout_runs/B/q03w/PRODUCER.json');working=old['frames'][0]['pose']
    outputs={};references=None
    for k in ['coarse','within','over','v04']:
        folder=HERE if k=='v04' else OUT
        case=prior.source(k,folder);d=folder/'holdout_runs/B'/k
        prod,tx,rx=[read(d/s) for s in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        r=patch_review.score(case,read(folder/'TRUTH.json')[k],prod,tx,rx);proof=checked_probes(case['capture'],prod)
        own,src,z,_=raster(case['capture'],working)
        if references is None:references=[own,src,z]
        assert all(np.array_equal(a,b) for a,b in zip((own,src,z),references,strict=True))
        oi=prod['facts']['focus']['object']['object_index'];assert int(((own==oi)&(src==0)).sum())==4358
        stage=prod['focus_occluder_edge']['cross_plane'];plate=case['capture']['meshes'][-1]
        rec=outputs[k]=dict(panel_triangles=len(plate['faces']),known_view_pixels=4358,whole_frame_equal=True,observed_pixels=r['optic']['selected'],distance=r['witness']['distance_m'],stop=stage['state'],public_status=r['status'],fine_checks=stage['faces_scanned'],cell_checks=stage['cell_checks'],eligibles=(proof.get('scope') or {}).get('retained',stage['input_faces']),rx=sha(d/'RESPONSE.json'))
    prior.write(OUT/'RESULT.json',outputs);print([(k,r['panel_triangles'],r['eligibles'],r['observed_pixels'],r['stop']) for k,r in outputs.items()],flush=True)
if __name__=='__main__':
    build()
    prior.run(OUT,'B',HERE.parents[1]/'install/candidate-site')
    score()
