"""Bind each archived historical call to its previous capture, public request and newly installed result, then re-render the actual frames."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import LAST,PREV,prior
from edge_certificate import proof
from scope_review import examine
from scope_certificates import verify
from history_finite import connection

def signature(cap,args):return sha256(prior.g.canonical([cap,args])).hexdigest()
def sha(p):return sha256(p.read_bytes()).hexdigest()
def load_case(area):
    tx,rx=connection(area);assert tx['params']['name']=='human_eye_scene_observe'
    return prior.read(area/'CAPTURE.json'),tx,rx

def main():
    old=prior.read(PREV/'HISTORICAL.json')
    labels=set(old['results']['B']);assert len(labels)==78
    past=LAST/'preflight/installed_regression';root=HERE.parents[1]/'preflight/installed_regression'
    sources={}
    for k in labels:
        cap,tx,_=load_case(past/k/'B')
        sources[k]=signature(cap,tx['params']['arguments'])
    assert len(set(sources.values()))==77 and sources['t15']==sources['e09']
    found={a:{} for a in 'AB'}
    for k in sorted(labels):
        for a in 'AB':
            options=[root/k/a,root.with_name('installed_regression_final')/k/a]
            area,=[v for v in options if (v/'PROCESS.json').is_file()]
            proc=prior.read(area/'PROCESS.json');assert proc['exit']==0
            cap,tx,rx=load_case(area);args=tx['params']['arguments'];assert sources[k]==signature(cap,args)
            w=prior.read(area/'WORK.json');assert 'stdio_eof' in w['closed']
            blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
            if rx['result'].get('isError'):
                assert not w['producer'] and len(blocks)==1 and body['error']=='Attention raster pixel work budget exceeded'
                record=dict(status='error',error=body['error'])
            else:
                p,=w['producer']
                row=examine(dict(id=k,capture=cap,arguments=args),p,body,blocks,use_rays=False)
                scope=verify(cap,p);cert=proof(cap,p)
                record={name:row[name] for name in ['status','reason','public','optic','witness','rendered'] if name in row}
                record['scope_certificate']=scope;record['edge_certificate']=cert
                record['max_localized']=cert['max_total_extra'] if cert else p['work'].get('focus_localized_probe_samples',0)
                assert record['max_localized']<=64 and record['rendered']<=2
            if a=='A':
                priorrow=old['results']['B'][k];assert priorrow['status']==record['status']
                if 'optic' in record:
                    for field in ('selected','image_sha'):assert priorrow['optic'][field]==record['optic'][field]
            record.update(tx_sha=sha(area/'TX.bin'),rx_sha=sha(area/'RX.bin'),source_request_sha=sources[k])
            found[a][k]=record
        print(k,found['A'][k]['status'],found['B'][k]['status'],flush=True)
    groups={a:{s:sorted(k for k,r in v.items() if r['status']==s) for s in ('complete','unknown','error')} for a,v in found.items()}
    before,after=[set(groups[a]['complete']) for a in 'AB']
    assert len(before)==62
    out=dict(captured_labels=78,distinct_inputs=77,reused_geometry_labels=['e09','t15'],processes=156,statuses=groups,
             lost=sorted(before-after),new=sorted(after-before),same_errors=groups['A']['error']==groups['B']['error'],results=found)
    prior.write(HERE/'HISTORICAL.json',out)
    print('historic',len(before),len(after),out['lost'],out['new'],out['same_errors'],flush=True)
if __name__=='__main__':main()
