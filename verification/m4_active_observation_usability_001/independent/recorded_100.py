"""Recompute the 100 recorded A/B comparisons from their public wires, captures and captured frame arrays."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from chain_inputs import PREVIOUS,prior
from patch_history import artifact,sig
from scope_review import examine
def run():
    r=ROOT/'preflight';public=prior.read(r/'installed_regression_final/RESULT.json')
    rows={};previous=prior.read(PREVIOUS/'HISTORICAL_THIS_BATCH.json')
    for label in sorted(public['cases']):
        rows[label]={};bound=None
        for arm in 'AB':
            if arm=='A':
                area=r/'installed_regression_baseline'/label
                if not (area/'PROCESS.json').is_file():area=r/'known_p05_failure'/label
            else:area=r/'installed_regression_final'/label/'B'
            tx,rx,cap,work=artifact(area)
            bind=sig(cap,tx['params']['arguments']);raw=rx['result']['content']
            if arm=='B':assert bind==bound
            bound=bind
            body=json.loads(raw[0]['text'])
            if rx['result'].get('isError'):
                assert not work['producer'] and len(raw)==1 and body['error']=='Attention raster pixel work budget exceeded'
                row={'status':'error','reason':body['error'],'rasters':0}
                # The producer may reject after a raster attempt; the case-level actual count stays in the original receipt.
            else:
                p,=work['producer']
                v=examine(dict(id=label,capture=cap,arguments=tx['params']['arguments']),p,body,raw,use_rays=False)
                row=dict(status=v['status'],reason=v['reason'],rasters=v['rendered'],pixels=v['optic']['selected'],png_sha256=v['optic']['image_sha'])
                assert row['rasters']<=2 and v['optic']['all_objects_owner_or_source_mismatches']==0
            official=public['cases'][label][arm]
            assert row['status']==official['status'] and sha256((area/'CAPTURE.json').read_bytes()).hexdigest()==official['capture_sha256']
            if 'pixels' in row:
                assert row['rasters']==official['actual_rasters'] and row['pixels']==official['frames'][-1]['pixels']
            if label in previous['cases']:
                old=previous['cases'][label]['B']
                assert old['source_request_sha']==bind
                if arm=='A':
                    assert row['status']==old['status']
                    if 'pixels' in row:assert (row['pixels'],row['png_sha256'])==(old['optic']['selected'],old['optic']['image_sha'])
            row.update(rx_sha256=sha256((area/'RX.bin').read_bytes()).hexdigest(),capture_and_request=bind)
            rows[label][arm]=row
    assert len(rows)==100
    sets={a:{s:sorted(k for k,v in rows.items() if v[a]['status']==s) for s in ('complete','unknown','error')} for a in 'AB'}
    lost=set(sets['A']['complete'])-set(sets['B']['complete'])
    existing62={k for k,v in previous['cases'].items() if v['B']['status']=='complete'}
    assert len(existing62)==62 and existing62<=set(sets['B']['complete'])
    assert not lost and sets['A']['error']==sets['B']['error'] and len(sets['B']['error'])==2
    out=dict(cases=rows,labels=100,wire_results=200,legacy62_retained=len(existing62),statuses=sets,
             improved=sorted(set(sets['B']['complete'])-set(sets['A']['complete'])),lost=sorted(lost))
    prior.write(HERE/'RECORDED_100.json',out)
    print({a:{k:len(v) for k,v in s.items()} for a,s in sets.items()},out['improved'])
if __name__=='__main__':run()
