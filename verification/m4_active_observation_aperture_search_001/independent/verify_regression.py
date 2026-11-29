"""Read every underlying pair from the released comparison, including errors and zero-frame unknown results."""
from hashlib import sha256
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from geometry_checks import read,sha,prior,ROOT,DENSE,contour_proof,CROSS as PREVIOUS
from patch_history import artifact,sig
from scope_review import examine

def verify():
    pre=ROOT/'preflight';end=pre/'installed_regression_final'
    matrix=read(end/'RESULT.json')['suites']
    former=ROOT.parent/'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
    last=read(former/'review/admin/REGRESSION.json')['rows']
    fresh=read(former/'review/admin/BLIND_RESULT.json')
    sys.path.insert(0,str(former/'review/admin'))
    import aperture_review as old_optics
    captured=old_optics.actual_captures('B')
    all_counts={};rows={}
    for group,items in matrix.items():
        rows[group]={};counts={'A':0,'B':0};losses=[];gains=[]
        for k,expected in items.items():
            row=rows[group][k]={}
            for arm in 'AB':
                d=end/group/k/'B' if arm=='B' else ((pre/'known_aperture_failure'/group/k) if group in ('native_source_3','revealed_4') else (pre/'installed_regression_baseline'/group/k))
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
                    if group in ('surface_4','prior_holdout_8','revealed_4','native_source_3'):
                        out['checked_evidence']=contour_proof(cap,prod)
                    if 'optic' in v:
                        assert v['optic']['all_objects_owner_or_source_mismatches']==0
                        out.update(pixels=v['optic']['selected'],png=v['optic']['image_sha'])
                        assert out['pixels']==expected[arm]['pixels']
                    else:assert not v['rendered'] and len(blocks)==1
                assert out['status']==expected[arm]['status']
                if group in last:
                    reference=last[group][k]['B']
                    assert key==reference['capture_request'] and reference['status']==out['status']
                    if 'pixels' in out:assert (out['pixels'],out['png'])==(reference['pixels'],reference['png'])
                elif group=='revealed_4':
                    src=prior.source(k,former/'review/admin/qualified')
                    assert key==sig(src['capture'],src['arguments'])
                    if arm=='A' or k!='w01':
                        assert (out['status'],out['pixels'],out['png'])==(fresh[k]['B']['status'],fresh[k]['B']['pixels'],fresh[k]['B']['final_png'])
                elif group=='native_source_3':
                    assert cap==captured[k]
                    wire=read(former/'slots/B/WIRE_INDEX.json')
                    rec,=[w for w in wire if w['label']==k]
                    assert args==read(former/'slots/B/wire'/f"{rec['id']:03}"/'TX.bin')['params']['arguments']
                    if arm=='A' or k!='hole_open':assert out['status']=='unknown' and out['pixels']==0
                else:raise AssertionError(group)
                row[arm]=dict(**out,capture_request=key,rx=sha(d/'RX.bin'))
                counts[arm]+=out['status']=='complete'
            if row['A']['status']=='complete' and row['B']['status']!='complete':losses.append(k)
            if row['A']['status']!='complete' and row['B']['status']=='complete':gains.append(k)
        all_counts[group]=dict(labels=len(items),public_exchanges=2*len(items),success=counts,lost=losses,recovered=gains)
        assert not losses
    assert sum(t['public_exchanges'] for t in all_counts.values())==388
    prior.write(HERE/'REGRESSION.json',dict(groups=all_counts,rows=rows))
    print(all_counts,flush=True)
if __name__=='__main__':verify()
