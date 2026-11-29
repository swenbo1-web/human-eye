"""Recompute every original historical public result from its native capture and its actual image arrays."""
from pathlib import Path
from hashlib import sha256
import json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));from verify_holdout import prior
from patch_history import artifact,sig
from scope_review import examine

def run():
    r=ROOT/'preflight';reg=prior.read(r/'installed_regression_final/RESULT.json')
    previous=prior.read(ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001/review/admin/RECORDED_100.json')
    rows={}
    for label,expected in reg['cases'].items():
        item=rows[label]={};bind=None
        for arm in 'AB':
            area=(r/'installed_regression_final'/label/'B') if arm=='B' else r/'installed_regression_baseline'/label
            if not (area/'PROCESS.json').is_file():area=r/'known_crossing_failure'/label
            tx,rx,cap,work=artifact(area);identity=sig(cap,tx['params']['arguments'])
            assert bind is None or bind==identity
            bind=identity;raw=rx['result']['content'];body=json.loads(raw[0]['text'])
            if rx['result'].get('isError'):
                assert len(raw)==1 and not work['producer'] and body['error']=='Attention raster pixel work budget exceeded'
                out=dict(status='error',reason=body['error'])
            else:
                p,=work['producer']
                v=examine(dict(id=label,capture=cap,arguments=tx['params']['arguments']),p,body,raw,use_rays=False)
                assert v['rendered']<=2 and v['optic']['all_objects_owner_or_source_mismatches']==0
                out=dict(status=v['status'],reason=v['reason'],pixels=v['optic']['selected'],rasters=v['rendered'],png=v['optic']['image_sha'])
                assert out['pixels']==expected[arm]['frames'][-1]['pixels'] and out['rasters']==expected[arm]['actual_rasters']
            assert out['status']==expected[arm]['status']
            if arm=='A' and label in previous['cases']:
                old=previous['cases'][label]['B']
                assert identity==old['capture_and_request'] and old['status']==out['status']
                if 'pixels' in out:assert old['pixels']==out['pixels'] and old['png_sha256']==out['png']
            item[arm]=dict(**out,rx=sha256((area/'RX.bin').read_bytes()).hexdigest(),capture_request=identity)
    assert len(rows)==107 and set(previous['cases'])<=set(rows)
    good={a:{k for k,v in rows.items() if v[a]['status']=='complete'} for a in 'AB'}
    err={a:{k for k,v in rows.items() if v[a]['status']=='error'} for a in 'AB'}
    assert err['A']==err['B']=={'t10','t11'} and not good['A']-good['B']
    other=set(rows)-set(previous['cases'])
    out=dict(cases=rows,labels=len(rows),wires=2*len(rows),success={a:len(g) for a,g in good.items()},
             old100={a:len(g&set(previous['cases'])) for a,g in good.items()},legacy62=previous['legacy62_retained'],
             gain=sorted(good['B']-good['A']),extra_labels=sorted(other),original_budget_rejects=sorted(err['B']))
    prior.write(HERE/'HISTORY.json',out); print({k:v for k,v in out.items() if k!='cases'},flush=True)
if __name__=='__main__':run()
