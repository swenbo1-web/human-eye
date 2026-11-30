"""Load only the preceding batch's two revealed rotation inputs and signed evidence."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

REACHABLE='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
BASELINE='324f24e9e8b4575cb173c9c4de189c670ce6e6f2'
CUSTODY='d4b7c8d2e765358112848d0dd2275ba24d94b4e1cd72d7cb9a76b84d95984fed'
CASES={'r02':'393f7b2471452655f11d509f205dd7c9445d2c510cbad410db73f7be5dfb8192',
       'r04':'b7b42bec0d35419a783f2db1aa7646c915e8b56c9d1efaddb593b4d82e4f5a14'}


def verified(record):
    path=Path(record['path']).resolve(strict=True)
    assert stock.pin(path)==record
    return path


def inputs(root):
    previous=root.parent/REACHABLE
    rev=previous/'review/admin'
    official=stock.pin(root/'review/ADMISSION.json')
    admin=stock.read(verified(official))
    plan=stock.pinned(root/'review/PLAN.md',admin['plan_sha256'])
    custody=stock.pinned(previous/'preflight/INSTALL_CUSTODY.json',CUSTODY)
    assert stock.read(verified(custody))['candidate_commit']==admin['B']['commit']==BASELINE
    meta={'plan':plan,'admission':official,'baseline':custody}
    meta['revealed_index']=stock.pinned(rev/'inputs/INDEX.json',admin['disclosed_four_sha256'])
    meta['old_proof']=stock.pinned(rev/'BLIND_SCORE.json',admin['w']['BLIND_SCORE.json'])
    meta['prior_chart']=stock.pinned(rev/'CHART_CANDIDATES.json',admin['w']['CHART_CANDIDATES.json'])
    meta['old_camera_truth']=stock.pin(rev/'BASELINE.json')
    old=stock.read(verified(meta['old_camera_truth']))
    meta['parent_source_transform']=stock.pinned(
        root.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001/review/admin/TRUTH.json',
        '7a0f2f00b29a88a248bd79bfbb74462bf949e111496e358d2b471ffe451f7986')
    docs={}
    records={}
    score=stock.read(verified(meta['old_proof']))
    index=stock.read(verified(meta['revealed_index']))
    for label,sha in CASES.items():
        assert index[label]==score[label]['input_sha256']==sha
        record=stock.pinned(rev/'inputs'/f'{label}.json',sha)
        docs[label]=stock.read(verified(record))
        records[label]=record
        assert old[label]['target']==docs[label]['arguments']['query']['objects'][0]['name']
        assert old[label]['reference']==docs[label]['arguments']['query']['focus']['task_region']['reference']['name']
        assert old[label]['source']==0
        assert old[label]['closed']==(label=='r04')
    assert docs['r02']['capture']['meshes']==docs['r04']['capture']['meshes'][1:]
    assert docs['r02']['arguments']==docs['r04']['arguments']
    assert old['r02']['rotation']==old['r04']['rotation']==[[1,0,0],[0,0,-1],[0,1,0]]
    return dict(meta,revealed=records),docs,old


if __name__=='__main__':
    records,cases,review=inputs(Path(sys.argv[1]).resolve(strict=True))
    print([(key,len(row['capture']['meshes'])) for key,row in cases.items()])
