"""Measure actual exact cross-product widths separately from all latency measurements."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from math import gcd
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'bvh_ordered'),str(HERE.parent)]
from adaptive_pool import bind, check
from adaptive_study import write
from bvh_ordered.field import load
from run_bvh_live_051 import sha
from scan_profile import load_fixture


def run(root):
    plan = load(root/'PLAN.json')
    arm = plan['arms']['python']
    identity = bind(arm['release'],arm)
    from human_eye_plugin import surface_proximity as r3, _surface_proximity_032 as old, task_query, surface_scan
    from human_eye_plugin.scene_cache import SpatialSceneCache
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    archive = Path(plan['archive'])
    check(sha(archive/'PLAN_FIELD_INDEX.json')==plan['fields_identity'] and
          sha(archive/'FIELD_RESULTS.json')==plan['fields_results'],'sealed captures')
    index,summary = (load(archive/f) for f in ('PLAN_FIELD_INDEX.json','FIELD_RESULTS.json'))
    result = {}
    for case in ('G60_first','Assembly_first','Panels_first','Contact_control','G508'):
        buckets = {}
        def record(key,width):
            buckets.setdefault(key,Counter())[width] += 1
        def closer(fn,tag,reduce_first):
            def observed(n,d,best,**kw):
                if best is not None:
                    g = gcd(n,d) if reduce_first or n.bit_length()>4096 or d.bit_length()>4096 else 1
                    width = max((n//g*best[1]).bit_length(), (d//g*best[0]).bit_length())
                    record(tag+'/closer',width)
                return fn(n,d,best,**kw)
            return observed
        def interval(fn,tag):
            def observed(*args):
                lo,hi = fn(*args)
                record(tag+'/axis_interval',max((lo[0]*hi[1]).bit_length(),(hi[0]*lo[1]).bit_length()))
                return lo,hi
            return observed
        cache = SpatialSceneCache(max_bytes=2*1024*1024)
        with ExitStack() as patches:
            for mod,tag,name in [(old,'032','_crossing_axis_interval'),(r3,'r3','_slice_axis_endpoints')]:
                patches.enter_context(patch.object(mod,'_closer',closer(mod._closer,tag,mod is old)))
                patches.enter_context(patch.object(mod,name,interval(getattr(mod,name),tag)))
            if case == 'G508':
                window = root/'heavy/field/G508/1'
                accepted = load(window/'accepted.json')
                slot = window/accepted['attempt']
                check(sha(slot/'result.json')==accepted['sha256'],'G508 accepted pair')
                lines = (slot/'native/call_1/stdout.txt').read_bytes()
                check(lines.startswith(b'HUMAN_EYE_BLENDER_MCP:'),'private geometry envelope')
                packet = SceneDeltaDecoder().apply(json.loads(lines.split(b':',1)[1])['result'])
                wire = [json.loads(l) for l in (slot/'service/wire.jsonl').read_bytes().splitlines()]
                expected = next(json.loads(v['result']['content'][0]['text']) for v in wire if 'content' in v.get('result',{}))
                actual = task_query.surface_nearest_result(packet,cache,lambda stage:None,_identity=identity)
                names = {m['object_id']:m['name'] for m in packet['capture']['meshes']}
                def named(oid):
                    return dict(id=oid,name=names[oid])
                actual['focal'] = named(actual.pop('focal_id'))
                nearest = actual.pop('nearest_ids')
                actual['nearest_objects'] = None if nearest is None else list(map(named,nearest))
                actual['best_known_objects'] = list(map(named,actual.pop('best_known_ids')))
                actual['best_known_evidence'] = [dict(candidate=named(row['object_id']),
                    **{k:v for k,v in row.items() if k!='object_id'}) for row in actual['best_known_evidence']]
                actual['unresolved'] = [dict(named(oid),reason=reason) for oid,reason in sorted(actual['unresolved'].items())]
                actual.pop('excluded')
            else:
                packet, deps, expected, _ = load_fixture(archive,index,summary,case,1)
                actual = surface_scan.surface_scan_result(packet,cache,lambda stage:None,_identity=identity,_dependencies=deps)
        original = {k:v for k,v in expected.items() if k!='trace_id'}
        original['binding'] = {k:v for k,v in original['binding'].items() if k in actual['binding']}
        check(actual==original,'width sampling preserved real answer')
        result[case] = {key:dict(count=sum(values.values()),maximum=max(values),
                            over_64=sum(n for bits,n in values.items() if bits>64),
                            over_128=sum(n for bits,n in values.items() if bits>128),
                            over_256=sum(n for bits,n in values.items() if bits>256)) for key,values in buckets.items()}
    write(root/'WIDTHS.json',result)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    run(parser.parse_args().root.resolve())
