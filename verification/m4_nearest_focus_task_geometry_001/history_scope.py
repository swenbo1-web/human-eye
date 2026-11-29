"""Join 156 installed stdio calls to their frozen historical inputs and independently grade each original response."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import OLD,prior,digest
from scope_review import examine
from scope_certificates import verify
from history_finite import data_for,connection

def run():
    metrics=prior.read(OLD/'review/admin/INDEPENDENT_METRICS.json')
    root=HERE.parents[1]/'preflight/installed_regression'
    regs=prior.read(root/'RESULT.json');assert len(regs['cases'])==78
    original={k:data_for(k) for k in metrics['historical']['results']}
    original.update({k:prior.source(k,OLD/'review/admin') for k in metrics['blind']['cases']})
    signatures={digest(prior.g.canonical([d['capture'],d['arguments']])):k for k,d in original.items()}
    assert len(original)==78 and len(signatures)==77
    # The closed same-owner geometry occurs twice, under two genuine historical labels.
    cohorts={}
    for name,d in original.items():
        cohorts.setdefault(digest(prior.g.canonical([d['capture'],d['arguments']])),[]).append(name)
    assert [set(names) for names in cohorts.values() if len(names)>1]==[{'t15','e09'}]
    found={a:{} for a in 'AB'}
    for proc in sorted(root.glob('*/*/PROCESS.json')):
        area=proc.parent;arm=area.name
        assert arm in found and prior.read(proc)['exit']==0
        cap=prior.read(area/'CAPTURE.json');tx,rx=connection(area)
        matching=cohorts[digest(prior.g.canonical([cap,tx['params']['arguments']]))]
        key=matching[0] if len(matching)==1 else area.parent.name
        assert key in matching
        assert key not in found[arm] and tx['params']['name']=='human_eye_scene_observe'
        work=prior.read(area/'WORK.json');assert 'stdio_eof' in work['closed']
        blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
        if rx['result'].get('isError'):
            assert not work['producer'] and len(blocks)==1 and body['error']=='Attention raster pixel work budget exceeded'
            report=dict(status='error',error=body['error'])
        else:
            prod,=work['producer']
            report=examine(dict(original[key],id=key),prod,body,blocks,use_rays=key in ('e13','e14','t18','a06'))
            report['scope_proof']=verify(cap,prod)
        if arm=='A':
            prev=metrics['historical']['results'][key]['B'] if key in metrics['historical']['results'] else metrics['blind']['cases'][key]['B']
            assert report['status']==prev['status']
            if 'public' in report:
                assert report['public']['selected_pixels']==prev['public']['selected_pixels'] and report['public']['anchor']==prev['public']['anchor']
        found[arm][key]={k:report[k] for k in ('status','reason','public','optic','scope_proof','witness','error','rays','rendered') if k in report}
        found[arm][key]['tx_sha']=sha256((area/'TX.bin').read_bytes()).hexdigest()
        found[arm][key]['rx_sha']=sha256((area/'RX.bin').read_bytes()).hexdigest()
        if key in ('e14','e13','a06','t18'):
            print(arm,key,report['status'],report.get('public',{}).get('selected_pixels'),flush=True)
    gates={}
    for a,j in found.items():
        assert set(j)==set(original)
        gates[a]={item:sorted(k for k,r in j.items() if r['status']==item) for item in ('complete','unknown','error')}
    old=set(metrics['historical']['union_to_preserve'])
    held=set(metrics['blind']['successful']['B'])
    output=dict(total=78,distinct_capture_request_pairs=len(cohorts),repeated_inputs=['t15','e09'],processes=156,previous_64=sorted(metrics['historical']['results']),required_51=sorted(old),
                later_14=list(metrics['blind']['cases']),later_10=sorted(held),results=found,statuses=gates,
                lost_A_successes=sorted(set(gates['A']['complete'])-set(gates['B']['complete'])),
                missed_historical_51=sorted(old-set(gates['B']['complete'])),
                new=sorted(set(gates['B']['complete'])-set(gates['A']['complete'])))
    prior.write(HERE/'HISTORICAL.json',output)
    print(len(gates['A']['complete']),len(gates['B']['complete']),output['new'],output['lost_A_successes'],flush=True)
if __name__=='__main__':run()
