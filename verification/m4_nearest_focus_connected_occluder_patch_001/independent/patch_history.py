"""Match each historical request and complete capture to the retained result on the previous candidate; independently score the new results."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch_inputs import LAST,PREVIOUS,prior
from history_finite import connection
from scope_review import examine

ROOT=HERE.parents[1]
def sig(cap,args):return sha256(prior.g.canonical([cap,args])).hexdigest()
def sha(path):return sha256(path.read_bytes()).hexdigest()
def history_paths(root):
    records={}
    for f in sorted((root/'preflight').glob('installed_regression*/*/*/PROCESS.json')):
        if f.parent.name not in ('A','B'):continue
        k=(f.parent.parent.name,f.parent.name)
        if k in records:raise ValueError(('two independent runs of one historical label',k))
        records[k]=f.parent
    for group in ('installed_regression_baseline','known_weld_failure'):
        for f in (root/'preflight'/group).glob('*/PROCESS.json'):
            k=(f.parent.name,'A')
            if k in records:
                assert root != ROOT
                continue
            records[k]=f.parent
    return records

def artifact(area):
    tx,rx=connection(area);cap=prior.read(area/'CAPTURE.json')
    work=prior.read(area/'WORK.json');proc=prior.read(area/'PROCESS.json')
    assert proc['exit']==0 and tx['params']['name']=='human_eye_scene_observe' and 'stdio_eof' in work['closed']
    return tx,rx,cap,work

def main():
    established=prior.read(PREVIOUS/'HISTORICAL.json');labels=set(established['results']['B'])
    assert len(labels)==78 and len(established['statuses']['B']['complete'])==62
    stable=history_paths(LAST);new=history_paths(ROOT);cases={}
    for k in sorted(labels):
        ot,orr,oc,ow=artifact(stable[k,'B'])
        binding=sig(oc,ot['params']['arguments']);actual={}
        for arm in 'AB':
            # If the run uses the verified original A replay from the previous batch, its complete
            # response can be used without counting a second program run. B always needs a new record.
            inherited=(k,arm) not in new and arm=='A'
            area=stable[k,'B'] if inherited else new[k,arm]
            tx,rx,cap,w=artifact(area);assert sig(cap,tx['params']['arguments'])==binding
            blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
            if rx['result'].get('isError'):
                assert not w['producer'] and len(blocks)==1 and body['error']=='Attention raster pixel work budget exceeded'
                r=dict(status='error',error=body['error'])
            else:
                p,=w['producer'];review=examine(dict(id=k,capture=cap,arguments=tx['params']['arguments']),p,body,blocks,use_rays=False)
                r={n:review[n] for n in ('status','reason','witness','optic','public','rendered') if n in review}
                assert r['rendered']<=2
            if arm=='A':
                previous=established['results']['B'][k];assert r['status']==previous['status']
                if 'optic' in r:assert (r['optic']['selected'],r['optic']['image_sha'])==(previous['optic']['selected'],previous['optic']['image_sha'])
            r.update(source_request_sha=binding,tx_sha=sha(area/'TX.bin'),rx_sha=sha(area/'RX.bin'),previous_closed_call_reused=inherited);actual[arm]=r
        cases[k]=actual
    statuses={a:{s:sorted(k for k,rs in cases.items() if rs[a]['status']==s) for s in ('complete','unknown','error')} for a in 'AB'}
    before,after=[set(statuses[a]['complete']) for a in 'AB']
    assert all(not r['A']['previous_closed_call_reused'] for r in cases.values())
    out=dict(labels=len(cases),distinct_capture_request_pairs=len({m['A']['source_request_sha'] for m in cases.values()}),
             retained_single_input_with_two_historical_labels=['t15','e09'],statuses=statuses,new=sorted(after-before),
             lost=sorted(before-after),new_errors=sorted(set(statuses['B']['error'])-set(statuses['A']['error'])),cases=cases)
    assert out['distinct_capture_request_pairs']==77 and cases['t15']['A']['source_request_sha']==cases['e09']['A']['source_request_sha']
    prior.write(HERE/'HISTORICAL_THIS_BATCH.json',out);print('historical',len(before),len(after),out['new'],out['lost'],out['new_errors'],flush=True)
if __name__=='__main__':main()
