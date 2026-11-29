"""Read every underlying pair from the released comparison, including errors and zero-frame unknown results."""
from hashlib import sha256
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from dense_checks import read,sha,prior,ROOT,PREVIOUS
from patch_history import artifact,sig
from scope_review import examine

def verify():
    pre=ROOT/'preflight';end=pre/'installed_regression_final'
    matrix=read(end/'RESULT.json')['suites']
    older=read(PREVIOUS/'HISTORY.json')['cases']
    old63=read(PREVIOUS/'qualified/B_REVIEW.json'); old5=read(PREVIOUS/'density_boundary/RESULT.json')
    all_counts={};rows={}
    for group,items in matrix.items():
        rows[group]={};counts={'A':0,'B':0};losses=[];gains=[]
        for k,expected in items.items():
            row=rows[group][k]={}
            for arm in 'AB':
                d=end/group/k/'B' if arm=='B' else ((pre/'known_density_failure'/k) if group=='density_5' else (pre/'installed_regression_baseline'/group/k))
                tx,rx,cap,work=artifact(d);args=tx['params']['arguments'];key=sig(cap,args)
                if arm=='B':assert key==row['A']['capture_request']
                blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
                if rx['result'].get('isError'):
                    assert group=='historical_107' and k in ('t10','t11') and body['error']=='Attention raster pixel work budget exceeded' and len(blocks)==1 and not work['producer']
                    out=dict(status='error',error=body['error'])
                else:
                    prod,=work['producer']
                    v=examine(dict(id=k,capture=cap,arguments=args),prod,body,blocks,use_rays=False)
                    assert v['rendered']==expected[arm]['actual_rasters'] and v['rendered']<=2
                    out=dict(status=v['status'],rasters=v['rendered'])
                    if 'optic' in v:
                        assert v['optic']['all_objects_owner_or_source_mismatches']==0
                        out.update(pixels=v['optic']['selected'],png=v['optic']['image_sha'])
                        assert out['pixels']==expected[arm]['pixels']
                    else:assert not v['rendered'] and len(blocks)==1
                assert out['status']==expected[arm]['status']
                if group=='independent_63':
                    src=prior.source(k,PREVIOUS/'qualified');ref=old63[k]
                    assert key==sig(src['capture'],src['arguments']) and ref['status']==out['status']
                    if 'pixels' in out:assert (out['pixels'],out['png'])==(ref['optic']['selected'],ref['optic']['image_sha'])
                elif group=='historical_107':
                    ref=older[k]['B']
                    assert key==ref['capture_request'] and ref['status']==out['status']
                    if 'pixels' in out:assert (out['pixels'],out['png'])==(ref['pixels'],ref['png'])
                else:
                    src=prior.source(k,PREVIOUS/'density_boundary')
                    assert key==sig(src['capture'],src['arguments'])
                    if arm=='A':assert out['pixels']==old5[k]['selected']
                row[arm]=dict(**out,capture_request=key,rx=sha(d/'RX.bin'))
                counts[arm]+=out['status']=='complete'
            if row['A']['status']=='complete' and row['B']['status']!='complete':losses.append(k)
            if row['A']['status']!='complete' and row['B']['status']=='complete':gains.append(k)
        all_counts[group]=dict(labels=len(items),public_exchanges=2*len(items),success=counts,lost=losses,recovered=gains)
        assert not losses
    assert sum(t['public_exchanges'] for t in all_counts.values())==350
    prior.write(HERE/'REGRESSION.json',dict(groups=all_counts,rows=rows))
    print(all_counts,flush=True)
if __name__=='__main__':verify()
