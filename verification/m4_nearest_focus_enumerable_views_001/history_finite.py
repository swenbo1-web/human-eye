"""Audit every public stdio exchange against the historical request, source, installation and original frame."""
import json
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import PREVIOUS,prior
from enumerable_review import schedule,public_evidence,remaining_truth
from historical_review import capture_source,initial_residual
from allocation_review import nearest,check
from review_geometry import witness
from finalize_iterative import spectrum

ROOT=HERE.parents[1]
OLD=prior.read(PREVIOUS/'INDEPENDENT_METRICS.json')
EXPECTED=list(OLD['historical']['results'])+list(OLD['independent']['results'])
assert len(EXPECTED)==len(set(EXPECTED))==64

def data_for(k):
    if k in OLD['independent']['results']:return prior.source(k,PREVIOUS)
    return capture_source(k)

def connection(path):
    txs=[json.loads(line) for line in (path/'TX.bin').read_bytes().splitlines()]
    rxs=[json.loads(line) for line in (path/'RX.bin').read_bytes().splitlines()]
    tx,=[q for q in txs if q.get('method')=='tools/call']
    rx,=[q for q in rxs if q.get('id')==tx['id']]
    assert tx['params']['name']=='human_eye_scene_observe'
    return tx,rx

def audit(k,path,arm,d):
    cap=prior.read(path/'CAPTURE.json');tx,rx=connection(path)
    assert cap==d['capture'] and tx['params']['arguments']==d['arguments']
    work=prior.read(path/'WORK.json')
    assert 'stdio_eof' in work['closed'] and prior.read(path/'PROCESS.json')['exit']==0
    blocks=rx['result']['content'];raw=blocks[0]['text'];body=json.loads(raw)
    result=dict(status=body['status'],complete=body['status']=='complete',text_bytes=len(raw.encode()),rx_bytes=(path/'RX.bin').stat().st_size)
    if rx['result'].get('isError'):
        assert len(blocks)==1 and not work['producer'] and body['error']=='Attention raster pixel work budget exceeded'
        return dict(**result,error=body['error'])
    assert len(blocks)==2 and not any('"'+key+'"' in raw for key in ('vertices_world','localized_probe','seed_samples','excluded_spans'))
    p,=work['producer'];assert body['facts']['focus']==p['facts']['focus']
    f=body['facts']['focus'];target=f['object']['object_name'];ref=f['reference']['object_name']
    w=witness(f,cap,(target,ref),nearest(cap,target,ref))
    sc=schedule(p,arm=='B');pu=public_evidence(body,blocks[1],cap)
    result.update(public=pu,exact_distance_squared=w['exact_squared_m2'],source_pair=w['nearest_source_pair'],work=p['work']['raster_completed'],schedule=sc)
    if k in ('a06','t18','t13','t09','a12') or k in OLD['independent']['results']:
        q=check(path,cap,p,body,blocks[1],target,ref,d,batches=True)
        result['optic']=spectrum(q['optic'])
        result['extra']=q['rays']['extra']
    if k in ('a06','t18'):
        result['first_windows']=initial_residual(cap,p)
        result['bounded_windows']=remaining_truth(p,sc,cap)
    return result

def main():
    root=ROOT/'preflight/installed_regression'
    # Bind paths via both original inputs regardless of the harness label.
    locations={arm:{} for arm in 'AB'}
    for path in root.rglob('CAPTURE.json'):
        dest=path.parent
        if dest.name not in locations or not (dest/'RX.bin').is_file():continue
        tx,_=connection(dest)
        key=sha256(prior.g.canonical([prior.read(path),tx['params']['arguments']])).hexdigest()
        assert key not in locations[dest.name],(dest.name,key)
        locations[dest.name][key]=dest
    records={}
    for k in EXPECTED:
        data=data_for(k)
        sig=sha256(prior.g.canonical([data['capture'],data['arguments']])).hexdigest()
        pair={arm:audit(k,locations[arm][sig],arm,data) for arm in 'AB'}
        for a,r in pair.items():
            if k in OLD['historical']['results']:
                prev=OLD['historical']['results'][k]['B']
                if a=='A':
                    assert r['status']==prev['status']
                    if 'public' in r:assert r['public']['anchor']==prev['public']['anchor']
            else:
                if a=='A':assert r['status']==OLD['independent']['results'][k]['B']['status']
        records[k]=pair
        if k in ('a06','t18') or pair['A']['status']!=pair['B']['status']:
            print(k,[(a,r['status'],r.get('public',{}).get('selected_pixels')) for a,r in pair.items()],flush=True)
    assert len(records)==64
    prior.write(HERE/'HISTORICAL.json',records)
if __name__=='__main__':main()
