"""Check a fixed installed kernel against archived, exhaustive 052/053 pair records."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archive','release','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--source',required=True)
    args = parser.parse_args()
    study = Path(__file__).resolve().parents[1]/'bvh_directions_053'
    sys.path.insert(0,str(study))
    from common import Archive, digest, require
    from kernel import frozen_fixtures
    archive = Archive(args.archive)
    receipts = json.loads((study/'RESULTS.json').read_bytes())['studies']
    launcher = runpy.run_path(str(args.release/'admin/target_runtime_entry.py'))
    binding = launcher['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0,binding['module_root'])
    ident,_ = launcher['verify_imported_runtime'](binding)
    require(ident['source_sha256']==args.source and len(ident['source_files'])==147,'installed source')
    from human_eye_plugin import _surface_proximity_032 as checked, surface_proximity as surface
    from human_eye_plugin.auto_router import _validated_scene

    class CancelProbe(Exception):
        pass
    def measure(left,right,stop=None):
        trace=hashlib.sha256()
        count=0
        def checkpoint(stage):
            nonlocal count
            count += 1
            trace.update(stage.encode()+b'\0')
            if count==stop:
                raise CancelProbe(stage)
        try:
            result=surface.measure_surface_proximity(left,right,checkpoint,retain_exact_rank=True,retain_witness_triangles=True)
        except CancelProbe as e:
            return dict(count=count,stage=str(e),order=trace.hexdigest())
        require(stop is None,'missing cancellation')
        return dict(result=digest(result),order=trace.hexdigest(),count=count)

    pairs,originals,cancelled={},{},{}
    for phase in ('original','edited'):
        for name in ('G508','Assembly'):
            packet=archive.json(f'captures/{phase}/candidate/{name}/capture.json')
            _,objects,_=_validated_scene(packet['capture'],_surface_nearest_capture=True,_annotate_scene=False)
            by_id={m.object_id:m for m in objects}
            focal=by_id.pop(packet['focal_id'])
            expected=(receipts['contact']['g508'][phase]['pairs'] if name=='G508'
                      else receipts['transfer']['queries'][phase+'_'+name]['direct_032'])
            for oid,saved in expected.items():
                ref=(saved['result'],saved['checkpoints_in_order']) if isinstance(saved,dict) else tuple(saved)
                row=measure(focal,by_id[oid])
                require((row['result'],row['order'])==ref,'052 pair result, work or checkpoint order')
                pairs[f'{phase}/{name}/{oid}']=row
    expected=archive.json('031_052.json')['rows']
    for name,(a,b) in frozen_fixtures().items():
        require(digest([a.to_dict(),b.to_dict()])==expected[name]['input_sha256'],'031 input')
        row=measure(a,b)
        require(row['result']==digest(expected[name]['result']) and
                row['order']==expected[name]['checkpoint_order_sha256'],'031 work or order')
        originals[name]=row
        cancelled[name]=[measure(a,b,pos) for pos in (401,40000)]
    def wide(name,z):
        return SimpleNamespace(object_id=name,name=name,vertices=[(-0.125,0.,z),(float(2**510),0.,z),
                               (0.,float(2**510),z)],faces=[(0,1,2)]*129)
    with patch.object(checked,'_crossing_axis_interval',create=True,side_effect=AssertionError('wide fast path')):
        wide_result=measure(wide('a',0.),wide('b',0.25))
    with args.output.open('x',encoding='utf8') as stream:
        json.dump(dict(source=args.source,pairs=pairs,historical=originals,cancelled=cancelled,wide=wide_result),stream,indent=2)
    print('verified',len(pairs),'032 pairs, three budget controls, six cancellation prefixes, wide fallback')


if __name__=='__main__':
    main()
