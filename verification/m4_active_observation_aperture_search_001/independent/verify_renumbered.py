"""Bind predispatch inputs and public wires to independent per-pixel and nearest-triangle evidence."""
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from geometry_checks import read,prior,contour_proof,sha
from scope_review import examine
from review_geometry import nearest,witness

def run():
    frozen=read(HERE.parent/'ADMISSION.json')
    for f,key in [('A_RESULT.json','reserved_installed_baseline_sha256'),('TRUTH.json','reserved_truth_sha256'),('holdout_inputs/INDEX.json','reserved_index_sha256')]:
        assert sha(HERE/f)==frozen[key]
    out={}
    for name,record in read(HERE/'holdout_inputs/INDEX.json').items():
        data=prior.source(name,HERE);cap=data['capture']
        assert sha(HERE/'holdout_inputs'/(name+'.json'))==record['sha256']
        truth=read(HERE/'TRUTH.json')[name]
        measurements=nearest(cap,truth['target_name'],truth['reference_name'])
        row=out[name]=dict(closed=truth['closed'],fixed_camera_pixels=truth['matching_pixels'])
        for arm in 'AB':
            d=HERE/'holdout_runs'/arm/name
            saved=read(HERE/(arm+'_RESULT.json'))[name]
            for f,h in saved['bindings'].items():assert sha(d/f)==h
            tx,rx,p=(read(d/f) for f in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
            assert tx['id']==rx['id'] and tx['params']['arguments']==data['arguments']
            blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
            sight=examine(data,p,body,blocks,use_rays=False)
            proof=contour_proof(cap,p)
            f=p['facts']['focus'];fr,=p['frames'];byte=b64decode(blocks[1]['data'],validate=True)
            assert byte==Path(fr['image_path']).read_bytes() and sha256(byte).hexdigest()==fr['image_sha256']
            nearest_proof=witness(f,cap,(truth['target_name'],truth['reference_name']),measurements)
            assert sight['optic']['all_objects_owner_or_source_mismatches']==0 and sight['optic']['selected']==saved['actual']
            row[arm]=dict(status=sight['status'],pixels=saved['actual'],rasters=sight['rendered'],first_png=p['constructed_frames'][0]['image_sha256'],
                png=fr['image_sha256'],probe=proof,public_anchor=f['sample'].get('sampled_pixel'),surface=f['complete_surface_visibility'],nearest=nearest_proof,public_rx=saved['bindings']['RESPONSE.json'])
        assert row['A']['first_png']==row['B']['first_png'] and row['A']['nearest']==row['B']['nearest']
        assert row['A']['surface']==row['B']['surface']=='unknown'
        assert not row['closed'] or row['B']['pixels']==0
    prior.write(HERE/'BLIND_RESULT.json',out)
    print([(k,v['A']['pixels'],v['B']['pixels']) for k,v in out.items()])

if __name__=='__main__':run()
