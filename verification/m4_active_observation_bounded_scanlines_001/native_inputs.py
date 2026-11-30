"""Read the two newly disclosed prior inputs and the exact rail activity."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PRIOR='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
BASELINE='15e83026826f64f792833b09c878066ab75068dd'
BASE_CUSTODY='9826bd26f6d1e12e136412ff78d66b7b002351de620a9a71b51e30fd01c36c21'
PLAN='d8e03aa1b1dac764035c7c0e27b4e42e0f03155a2acbd35f0c0ab72be5f8c82e'
CASES=('v01','v02')


def verified(record):
    path=Path(record['path']).resolve(strict=True)
    assert stock.pin(path)==record
    return path


def inputs(root):
    prior=root.parent/PRIOR
    earlier=root.parent/'M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
    reveal=prior/'review/admin'
    plan=stock.pinned(root/'review/PLAN.md',PLAN)
    adm=stock.pin(root/'review/ADMISSION.json')
    signed=stock.read(verified(adm))
    assert signed['plan_sha256']==PLAN and signed['base']['commit']==BASELINE
    custody=stock.pinned(prior/'preflight/INSTALL_CUSTODY.json',BASE_CUSTODY)
    assert stock.read(verified(custody))['candidate_commit']==BASELINE
    scores=stock.pinned(reveal/'BLIND_SCORE.json',signed['diagnostic_sha256']['BLIND_SCORE.json'])
    archived=stock.pinned(reveal/'BLIND_BASELINE.json','66319f705eeab6bae8ace288387a466601331d7eb452d5d5ccd44e104c5ee15d')
    index=stock.pinned(reveal/'inputs/INDEX.json','32a0322a0d4e88d444f3b068e5841792803fca04c1f107c287e5febedf321fc8')
    lane=stock.read(verified(index))
    score=stock.read(verified(scores))
    old=stock.read(verified(archived))
    data={}
    reveals={}
    for name in CASES:
        entry=signed['disclosed_inputs'][name]
        assert lane[name]==entry['file_sha']==score[name]['input_sha256']==old[name]['input_sha256']
        assert entry['C_actual_RX']==score[name]['rx']
        pin=stock.pinned(reveal/'inputs'/f'{name}.json',entry['file_sha'])
        reveals[name]=pin
        data[name]=stock.read(verified(pin))
        actual=data[name]['arguments']['query']
        assert old[name]['target']==actual['objects'][0]['name']
        assert old[name]['reference']==actual['focus']['task_region']['reference']['name']
        assert old[name]['source']==0 and old[name]['closed']==(name=='v02')
    target=old['v02']['enclosure']
    first,second=({m['name']:m for m in d['capture']['meshes']} for d in data.values())
    assert set(second)==set(first)|{target} and all(first[k]==second[k] for k in first)
    assert data['v01']['arguments']==data['v02']['arguments']
    assert old['v01']['proper_rotation']==old['v02']['proper_rotation']==[[0,-1,0],[0,0,1],[-1,0,0]]
    previous_rotation=stock.pinned(earlier/'review/admin/BASELINE.json',
                        '51831cadc8af57e966c1ceaa382eee74366ca3fd2e75ccd1678375247b5e7eb7')
    physical=stock.pinned(root.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001/review/admin/TRUTH.json',
                        '7a0f2f00b29a88a248bd79bfbb74462bf949e111496e358d2b471ffe451f7986')
    rail_root=prior/'recovery/slots/B'
    rail=stock.pinned(rail_root/'ordinary_rail.blend',
               'f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce')
    rail_raw=stock.pinned(rail_root/'initial_capture.json',
               '64ba34b1c8cf19b061f0702790b9255dd1a2f4c2fb93dda07c9011cc5eeb9c2a')
    close_pin=stock.pin(rail_root/'HOST_CLOSED.json')
    close=stock.read(verified(close_pin))
    assert close['raw_host_geometry_unchanged'] and close['restored_scope']=='RAIL' and close['initial']==rail_raw
    rail_request=stock.pinned(earlier/'preflight/fixture/REQUESTS.json',
                 'fe7d1a9bcad6cc50b30e1fa3721bc2e39e7159ef71e81e230750fc15014db4d6')
    return {'plan':plan,'admission':adm,'baseline':custody,'revealed':reveals,'revealed_score':scores,
            'revealed_index':index,'old_camera_truth':archived,'parent_source_transform':physical,
            'earlier_rotation':previous_rotation,'ordinary_rail_asset':rail,'ordinary_rail_capture':rail_raw,
            'ordinary_rail_closure':close_pin,'ordinary_rail_task':rail_request},data,old


if __name__=='__main__':
    p,d,_=inputs(Path(sys.argv[1]).resolve(strict=True))
    print([(name,len(q['capture']['meshes'])) for name,q in d.items()])
