"""Check raw public requests, actual frame optics and split/weld behavior independently."""
from hashlib import sha256
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from chain_inputs import GROUPS,prior
import patch_review

def score_arm(arm):
    rows={}
    truth=prior.read(HERE/'TRUTH.json')
    for case in prior.read(HERE/'holdout_inputs/INDEX.json'):
        data=prior.source(case,HERE)
        root=HERE/'holdout_runs'/arm/case
        producer,tx,rx=[prior.read(root/p) for p in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        row=patch_review.score(data,truth[case],producer,tx,rx)
        row['clock']=prior.read(root/'CLOCK.json')
        row['rx_sha256']=sha256((root/'RESPONSE.json').read_bytes()).hexdigest()
        rows[case]=row
        if case.startswith(('p05','q')):print(case,row['status'],row.get('optic',{}).get('selected'),flush=True)
    assert len(rows)==57
    prior.write(HERE/(arm+'_REVIEW.json'),rows)
    patch_review.HERE=HERE
    patch_review.PAIRS=GROUPS
    patch_review.paired(arm)

if __name__=='__main__':score_arm(sys.argv[1])
