"""Bind old and candidate raw replies to the previous independently checked source packs."""
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import json
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import task_geometry_truth as geom
from patch_history import artifact,sig
from run_task_only import read,save,digest
ROOT=HERE.parents[1]
OLD=ROOT.parent/'M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001/review/admin'
def core(frame):
    pk=Path(frame['image_path']); ar=Path(frame['arrays_path'])
    assert digest(pk)==frame['image_sha256'] and digest(ar)==frame['arrays_sha256']
    with np.load(ar,allow_pickle=False) as n:
        hashes={k:sha256(n[k].tobytes()).hexdigest() for k in ('color','depth','owners','triangle_ids','patch_owners')}
    return {'view':frame['view_name'],'pose':frame['pose'],'PNG':digest(pk),'arrays':hashes}
def main():
    p=ROOT/'preflight';m=read(p/'history_paired/RESULT.json')
    known=read(OLD/'REGRESSION.json')['rows']
    groups={}; counts={}
    for group,items in m['suites'].items():
        dest=groups[group]={}
        passed=0
        for label,summary in items.items():
            baseline=known[group][label]['B']
            original=None; packets={}
            for arm in 'AB':
                folder=p/'history_baseline'/group/label if arm=='A' else p/'history_paired'/group/label/'B'
                tx,rx,cap,work=artifact(folder)
                assert sig(cap,tx['params']['arguments'])==baseline['capture_request']
                content=rx['result']['content'];body=json.loads(content[0]['text'])
                assert body['status']==baseline['status']==summary[arm]['status']
                if baseline['status']=='error':
                    assert label in ('t10','t11') and body['error']==baseline['error']=='Attention raster pixel work budget exceeded'
                    assert len(content)==1 and not work['producer']
                    fact=dict(error=body['error'])
                else:
                    prod,=work['producer']
                    assert len(prod['constructed_frames'])==summary[arm]['actual_rasters']==baseline['rasters']
                    assert len(content)-1==len(prod['frames'])
                    frames=[core(f) for f in prod['constructed_frames']]
                    for packed,fr in zip(content[1:],prod['frames'],strict=True):
                        assert packed['type']=='image' and b64decode(packed['data'],validate=True)==Path(fr['image_path']).read_bytes()
                    focus=prod['facts'].get('focus',{}); sample=focus.get('sample') or {}
                    px=sample.get('primary_surface_pixels')
                    if 'pixels' in baseline:
                        assert px==baseline['pixels'] and prod['frames'][0]['image_sha256']==baseline['png']
                    fact=dict(status=body['status'],pixels=px,frames=frames,source=focus.get('primary_source_triangle_index'))
                if arm=='A':original=fact
                else:assert original==fact,(group,label)
                packets[arm]=digest(folder/'RX.bin')
            passed+=int(baseline['status']=='complete')
            dest[label]=dict(packets=packets,status=baseline['status'],pixels=baseline.get('pixels'),source_capture_binding=baseline['capture_request'])
        counts[group]=dict(labels=len(items),complete=passed)
    assert sum(v['labels'] for v in counts.values())==194
    assert m['gap_labels']=={'historical_107':['s03','s15','t08'],'independent_63':['h05','h09','h13']}
    save(HERE/'HISTORY_REVIEW.json',dict(groups=counts,packets=groups,known_reachable_unknown=m['gap_labels']))
    print(counts,flush=True)
if __name__=='__main__':main()
