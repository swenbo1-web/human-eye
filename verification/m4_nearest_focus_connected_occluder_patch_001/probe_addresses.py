"""Index the original bound rays, source rows, and metering from both closed Blender slots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
NAMES=('d01','d01_WARM','d01_NO_IMAGE','d02','d03','d04','d05','d06','SELF_OCCLUSION','VISIBLE')


def pin(root,path):
    raw=path.read_bytes()
    return {'path':path.relative_to(root).as_posix(),'bytes':len(raw),'sha256':sha256(raw).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


def addresses(edge):
    probes=[]
    stages=[edge,edge.get('patch_fallback',{})]
    views=sum(len(stage.get('candidates',{})) for stage in stages)
    assert views<=4
    checked=set()
    for stage in stages:
        for name,row in stage.get('candidates',{}).items():
            w,h=row['pose']['size_px']
            hits=0
            for sample in row['samples']:
                y,x=sample['row'],sample['column']
                assert 0<=y<h and 0<=x<w and (name,y,x) not in checked
                checked.add((name,y,x))
                hits+=sample['target_hit']
            assert hits==row['hits']
        for batch in stage.get('foreground_feedback',{}).get('batches',[]):
            begin,end=batch['sample_range']
            assert 0<end-begin<=8 and batch['total_samples']<=64
    assert len(checked)==edge['edge_local_samples']
    return len(checked),views


def index(root):
    assert root.name==BATCH
    audit=root/'postflight/FORMAL_AUDIT.json'
    assert read(audit)['passed']
    arms={}
    for arm in 'AB':
        slot=root/'slots'/arm
        rows={}
        for name in NAMES:
            case=slot/'cases'/name
            producer=read(case/'PRODUCER.json')
            frames=read(case/'FRAMES.json')
            rows[name]=row={key:pin(root,case/key) for key in ('PRODUCER.json','FRAMES.json','WORK.json')}
            row['actual_frames']=len(frames)
            stats=producer['work']
            extra=stats.get('focus_localized_probe_samples',0)+stats.get('focus_occluder_edge_probe_samples',0)
            assert extra<=64
            row['new_extra_probe_count']=extra
            stage=producer['stages'].get('focus_view_direction_selection')
            edge=producer.get('focus_occluder_edge')
            if stage and edge:
                count,views=addresses(edge)
                assert count==stats['focus_occluder_edge_probe_samples']
                assert all(producer['constructed_frames'][0][k]==value for k,value in edge['first_frame'].items())
                row['edge_probe_views']=views
                row['original_bound_edge_proof']=edge
            elif edge:
                assert not frames and extra==0
                row['reused_frame']=edge['first_frame']
            else:
                assert stats.get('focus_occluder_edge_probe_samples',0)==0
            row['all_metered_stage_ns']={k:v['elapsed_ns'] for k,v in producer['stages'].items()
                                         if isinstance(v,dict) and 'elapsed_ns' in v}
        arms[arm]={'closed':pin(root,slot/'RESULT.json'),'cases':rows}
    record={'passed':True,'audit':pin(root,audit),'arms':arms,'new_renders':0,'models':0}
    out=root/'postflight/PROBE_ADDRESS_INDEX.json'
    with out.open('x',encoding='utf8',newline='\n') as stream:
        json.dump(record,stream,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)
        stream.write('\n')
    assert read(out)==record
    print(json.dumps({'index':pin(root,out),'native_cases':len(NAMES)*2}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    index(parser.parse_args().root)

